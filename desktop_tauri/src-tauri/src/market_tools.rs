//! Local filters operate on projected item text only. The portal never accepts
//! arbitrary links or passes our HTTP client's session headers to the webview.
use crate::AppState;
use regex::RegexBuilder;
use tauri::{
    webview::NewWindowResponse, AppHandle, Manager, State, WebviewUrl, WebviewWindowBuilder,
};
use tauri_plugin_opener::OpenerExt;
use url::Url;

fn match_rows(pattern: &str, rows: &[String]) -> Result<Vec<usize>, String> {
    if pattern.is_empty() || pattern.chars().count() > 160 {
        return Err("正则长度应为 1 到 160 个字符。".into());
    }
    if rows.len() > 100 || rows.iter().any(|s| s.len() > 32 * 1024) {
        return Err("待筛选的物品文本过长，请缩小搜索范围。".into());
    }
    let re = RegexBuilder::new(pattern)
        .case_insensitive(true)
        .multi_line(true)
        .size_limit(512 * 1024)
        .dfa_size_limit(1024 * 1024)
        .nest_limit(24)
        .build()
        .map_err(|_| "正则语法有误或过于复杂，不支持环视及反向引用。")?;
    Ok(rows
        .iter()
        .enumerate()
        .filter_map(|(i, row)| re.is_match(row).then_some(i))
        .collect())
}

#[tauri::command]
pub async fn match_market_text(pattern: String, rows: Vec<String>) -> Result<Vec<usize>, String> {
    tokio::task::spawn_blocking(move || match_rows(&pattern, &rows))
        .await
        .map_err(|_| "本地正则筛选异常。")?
}

fn portal(realm: &str, league: &str, id: &str) -> Result<Url, String> {
    let base = match realm {
        "cn" => "https://poe.game.qq.com",
        "global" => "https://www.pathofexile.com",
        _ => return Err("请选择正确的市集区服。".into()),
    };
    if matches!(league.trim(), "" | "." | "..")
        || league.chars().count() > 100
        || league
            .chars()
            .any(|c| c.is_control() || matches!(c, '/' | '\\' | '?' | '#'))
        || (!id.is_empty() && !crate::market_client::valid_trade_query_id(id))
    {
        return Err("赛季或查询编号无效，请重新搜索。".into());
    }
    let mut url = Url::parse(base).unwrap();
    url.path_segments_mut()
        .unwrap()
        .extend(["trade2", "search", "poe2", league.trim()]);
    if !id.is_empty() {
        url.path_segments_mut().unwrap().push(id);
    }
    Ok(url)
}

#[tauri::command]
pub async fn open_market_portal(
    app: AppHandle,
    state: State<'_, AppState>,
    realm: String,
    league: Option<String>,
    query_id: Option<String>,
    external: bool,
) -> Result<(), String> {
    let league = league
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| state.cfg.get().active_league(Some(&realm)));
    let url = portal(&realm, &league, query_id.as_deref().unwrap_or(""))?;
    if external {
        return app
            .opener()
            .open_url(url.as_str(), None::<&str>)
            .map_err(|_| "打开浏览器失败。".into());
    }
    // Remote labels are deliberately absent from the local capability list.
    let label = format!("official-trade-{realm}");
    if let Some(win) = app.get_webview_window(&label) {
        return win
            .navigate(url)
            .and_then(|_| win.unminimize())
            .and_then(|_| win.show())
            .and_then(|_| win.set_focus())
            .map_err(|_| "打开官盘失败，按住 Shift 点击可用浏览器打开。".into());
    }
    let origin = url.origin();
    WebviewWindowBuilder::new(&app, label, WebviewUrl::External(url))
        .title(if realm == "cn" {
            "腾讯国服 · 官方市集"
        } else {
            "国际服 · 官方市集"
        })
        .inner_size(1140., 760.)
        .center()
        .resizable(true)
        .always_on_top(true)
        .on_navigation(move |u| {
            u.origin() == origin
                && u.scheme() == "https"
                && u.username().is_empty()
                && u.password().is_none()
        })
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .build()
        .map(|_| ())
        .map_err(|_| "官盘窗口打开失败，按住 Shift 点击可用浏览器打开。".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn official_trade_hosts_and_paths_are_bound_to_the_realm() {
        let global = portal("global", "League Name", "ab-12_C").unwrap();
        assert_eq!(
            global.as_str(),
            "https://www.pathofexile.com/trade2/search/poe2/League%20Name/ab-12_C"
        );
        let cn = portal("cn", "赛季", "").unwrap();
        assert_eq!(cn.host_str(), Some("poe.game.qq.com"));
        assert!(cn.path().ends_with("%E8%B5%9B%E5%AD%A3"));
        let long_id = "aB-1_2".repeat(33);
        let searched = portal("cn", "瓦尔克拉斯征服者", &long_id).unwrap();
        assert_eq!(searched.path_segments().unwrap().next_back(), Some(long_id.as_str()));
        assert!(portal("cn", "赛季", &"a".repeat(4097)).is_err());
        assert!(portal("cn", "赛季", "a/bc").is_err());
        assert!(portal("other", "League", "").is_err());
        assert!(portal("cn", "../invalid", "").is_err());
        assert!(portal("global", "League", "?redirect=https://example.com").is_err());
    }

    #[test]
    fn local_filter_is_bilingual_and_bounded() {
        let rows = vec![
            "最大生命 +112\n物等 87".into(),
            "65 to Maximum LIFE".into(),
            "抗性".into(),
        ];
        assert_eq!(match_rows("最大生命|maximum life", &rows).unwrap(), [0, 1]);
        assert_eq!(match_rows(r"^物等 8\d$", &rows).unwrap(), [0]);
        for pattern in ["[", "(?=life)", "a{9999999}"] {
            assert!(match_rows(pattern, &rows).is_err());
        }
        assert!(match_rows(&"a".repeat(161), &rows).is_err());
        assert!(match_rows("a", &vec![String::new(); 101]).is_err());
    }
}
