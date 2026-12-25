//! Optional, single-shot item interpretation. No account, clipboard or trade data.
use crate::market_client::shared_offline_index;
use reqwest::{redirect::Policy, Client, Response};
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::time::Duration;

const MODELS: &str = "http://127.0.0.1:11434/api/tags";
pub(crate) const CHAT: &str = "http://127.0.0.1:11434/api/chat";
const INSTRUCTION: &str = "用简体中文简短解读这件流放之路 2 物品。只据以下属性说明用途、关键属性和市集比较条件，不推测缺失属性，不报价、不推荐交易操作。";

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Facts {
    category: String,
    rarity: String,
    corrupted: bool,
    values: BTreeMap<String, f64>,
    mods: Vec<Mod>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Mod {
    id: String,
    value: Option<f64>,
    tier: Option<u32>,
}

// Recreate text exclusively from known labels, dictionary IDs and numbers.
// Never interpolate a raw name, comment, server URL, or clipboard line.
fn preview(facts: &Facts) -> Result<String, String> {
    let catalog: Value = serde_json::from_str(include_str!("market_client/categories.json"))
        .map_err(|_| "物品分类表读取失败")?;
    let category = catalog["categories"]
        .as_array()
        .and_then(|rows| rows.iter().find(|row| row[0] == facts.category))
        .and_then(|row| row[1].as_str())
        .ok_or("未识别物品分类，已停止解读")?;
    let rarity = match facts.rarity.as_str() {
        s @ ("普通" | "魔法" | "稀有" | "传奇" | "通货" | "宝石") => s,
        _ => "未标明",
    };
    let mut lines = vec![
        INSTRUCTION.to_string(),
        format!("分类：{category}，稀有度：{rarity}"),
    ];
    if facts.corrupted {
        lines.push("已腐化".into());
    }
    for label in [
        "物等",
        "品质",
        "宝石等级",
        "插槽",
        "物理秒伤",
        "元素秒伤",
        "总秒伤",
        "护甲",
        "闪避",
        "能量护盾",
        "格挡",
        "精魂",
        "引路阶",
        "掉图率",
        "怪群规模",
        "稀有怪物",
        "物品稀有度",
        "碑牌次数",
        "区域等级",
    ] {
        if let Some(n) = facts
            .values
            .get(label)
            .filter(|&&n| (0.0..=1_000_000.0).contains(&n) && n > 0.0)
        {
            lines.push(format!("{label}：{n}"));
        }
    }
    let index = shared_offline_index();
    for m in facts.mods.iter().take(16) {
        let Some(stat) = index.stats_by_id.get(&m.id) else {
            continue;
        };
        let label = if stat.cn.is_empty() {
            &stat.en
        } else {
            &stat.cn
        };
        let mut line = format!("词缀：{label}");
        if let Some(n) = m.value.filter(|v| v.abs() <= 1_000_000.0) {
            line.push_str(&format!("，数值 {n}"));
        }
        if let Some(tier) = m.tier.filter(|t| (1..=30).contains(t)) {
            line.push_str(&format!("，T{tier}"));
        }
        lines.push(line);
    }
    Ok(lines.join("\n"))
}

fn local_models(tags: &Value) -> Vec<String> {
    tags["models"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|row| row["remote_host"].is_null() && row["remote_model"].is_null())
        .filter_map(|row| row["name"].as_str())
        .filter(|name| {
            !name.is_empty()
                && name.len() <= 128
                && !name.to_ascii_lowercase().contains("cloud")
                && name
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b"_.:-".contains(&b))
        })
        .take(100)
        .map(str::to_owned)
        .collect()
}

pub(crate) fn client() -> Result<Client, String> {
    Client::builder()
        .no_proxy()
        .redirect(Policy::none())
        .connect_timeout(Duration::from_secs(2))
        .timeout(Duration::from_secs(90))
        .build()
        .map_err(|_| "初始化本机模型客户端失败".into())
}

pub(crate) async fn read_json(mut response: Response) -> Result<Value, String> {
    if !response.status().is_success() {
        return Err(format!(
            "本机模型服务返回 HTTP {}",
            response.status().as_u16()
        ));
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "读取本机数据失败")? {
        if bytes.len() + chunk.len() > 1_048_576 {
            return Err("本机响应过大".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "本机模型响应格式异常".into())
}

pub(crate) async fn installed(client: &Client) -> Result<Vec<String>, String> {
    let res = client
        .get(MODELS)
        .timeout(Duration::from_secs(4))
        .send()
        .await
        .map_err(|_| "未连接到本机 Ollama，请检查服务是否运行。")?;
    let models = local_models(&read_json(res).await?);
    if models.is_empty() {
        return Err("未找到可用的本机模型。".into());
    }
    Ok(models)
}

fn chat_body(
    model: &str,
    models: &[String],
    prompt: &str,
    approved: &str,
    confirmed: bool,
) -> Result<Value, String> {
    if !confirmed || approved != prompt || !models.iter().any(|m| m == model) {
        return Err("请重新预览内容并确认本次模型。".into());
    }
    Ok(json!({
        "model": model, "stream": false,
        "messages": [{ "role": "user", "content": prompt }],
        "options": { "num_predict": 640, "temperature": 0.2 }
    }))
}

#[tauri::command]
pub(crate) async fn price_ai_preview(facts: Facts) -> Result<Value, String> {
    let prompt = preview(&facts)?;
    // The inventory request carries no item data.
    let models = installed(&client()?).await?;
    Ok(json!({ "prompt": prompt, "models": models }))
}

#[tauri::command]
pub(crate) async fn price_ai_explain(
    facts: Facts,
    model: String,
    approved: String,
    confirmed: bool,
) -> Result<String, String> {
    if !confirmed {
        return Err("尚未确认本次请求".into());
    }
    let prompt = preview(&facts)?;
    let client = client()?;
    let body = chat_body(
        &model,
        &installed(&client).await?,
        &prompt,
        &approved,
        confirmed,
    )?;
    let response = client
        .post(CHAT)
        .json(&body)
        .send()
        .await
        .map_err(|_| "本机模型未响应或已超时")?;
    let data = read_json(response).await?;
    data["message"]["content"]
        .as_str()
        .map(str::trim)
        .filter(|text| !text.is_empty())
        .map(|text| text.chars().take(4096).collect())
        .ok_or_else(|| "本机模型没有返回解读内容".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_approved_attributes_reach_local_model() {
        let mut fixture = json!({
            "category": "weapon.bow", "rarity": "ACCOUNT_X", "corrupted": false,
            "values": {"总秒伤": 454, "CLIPBOARD_TEXT": 12345},
            "mods": [{"id":"PRIVATE_NOTE","value":321},{"id":"explicit.stat_210067635","value":18,"tier":2}]
        });
        let prompt = preview(&serde_json::from_value(fixture.clone()).unwrap()).unwrap();
        assert!(prompt.contains("总秒伤：454") && prompt.contains("数值 18"));
        assert!(
            !prompt.contains("PRIVATE")
                && !prompt.contains("ACCOUNT")
                && !prompt.contains("CLIPBOARD")
                && !prompt.contains("12345")
        );
        fixture["raw_text"] = json!("PRIVATE");
        assert!(serde_json::from_value::<Facts>(fixture).is_err());
        let models = local_models(&json!({"models":[
            {"name":"fixture:1b"}, {"name":"hosted:cloud"}, {"name":"alias","remote_host":"remote"},
            {"name":"http://remote"}, {"name":"hidden","remote_model":"hosted"}
        ]}));
        assert_eq!(models, ["fixture:1b"]);
        assert!(chat_body("fixture:1b", &models, &prompt, &prompt, false).is_err());
        assert!(chat_body("other", &models, &prompt, &prompt, true).is_err());
        assert!(chat_body("fixture:1b", &models, &prompt, "edited", true).is_err());
        let body = chat_body("fixture:1b", &models, &prompt, &prompt, true).unwrap();
        assert_eq!(body["messages"], json!([{"role":"user","content":prompt}]));
    }
}
