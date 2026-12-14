"""Tests for PoE2 Lab Workshop (Loot Filter, Global Localization, CN/Global Utility Patches)."""
from __future__ import annotations

import io
import json
import zipfile

from fastapi.testclient import TestClient

from server.main import app


client = TestClient(app)


def test_workshop_catalog_and_market_tiers():
    res = client.get("/api/workshop/catalog")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["bases_count"] >= 1500
    assert len(data["strictness_presets"]) == 6
    assert len(data["themes"]) == 4
    assert len(data["build_archetypes"]) >= 8
    assert data["market_tiers"]["t0_count"] >= 5
    # Verify uncut gems with "(Level ...)" are excluded from currency BaseType buckets
    for bucket in ("t0_top", "t1_top", "t2_top"):
        for row in data["market_tiers"][bucket]:
            assert "(" not in row["name_en"] and "（" not in row["name_cn"]


def test_loot_filter_preview_parse_and_dual_exports():
    # 1) Global EN + Build archetype + Custom rule
    cfg = {
        "filter_name": "TestRanger10",
        "strictness": 3,
        "server_lang": "global_en",
        "theme": "neversink_classic",
        "use_live_market": True,
        "build_archetype": "ranger_bow",
        "highlight_bases": ["Dualstring Bow"],
        "custom_sounds": {"t0": "divine.wav"},
        "custom_rules": [
            {
                "enabled": True,
                "action": "Show",
                "comment": "My Chase Bow",
                "conditions": ['BaseType "Dualstring Bow"', "ItemLevel >= 82"],
                "style": {"size": 44, "text": "255 255 255 255", "beam": "Red"},
                "custom_sound": "bow.wav",
            }
        ],
    }
    res = client.post("/api/workshop/filter/preview", json=cfg)
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    txt = body["filter_text"]
    assert 'CustomAlertSound "divine.wav"' in txt
    assert 'CustomAlertSound "bow.wav"' in txt
    assert "WaystoneTier >= 15" in txt
    assert "Uncut Skill Gem (Level" not in txt
    assert len(body["build_bases"]) >= 10

    # 2) CN Simplified Chinese export
    cn_res = client.post("/api/workshop/filter/preview", json={**cfg, "server_lang": "cn_zh"})
    assert cn_res.status_code == 200
    cn_txt = cn_res.json()["filter_text"]
    assert 'Class "引路石" "Waystones"' in cn_txt
    assert "神圣石" in cn_txt

    # 2b) Strict 1.0 linter validation on both EN & CN generated filters (must be 0 errors, 0 warnings!)
    for ftxt in (txt, cn_txt):
        v = client.post("/api/workshop/filter/validate", json={"raw_text": ftxt}).json()
        assert v["ok"] and v["valid"] and v["warning_count"] == 0, f"Filter lint issues: {v['issues']}"

    # 3) Parse round-trip
    parsed = client.post("/api/workshop/filter/parse", json={"raw_text": txt}).json()
    assert parsed["ok"] is True and parsed["rule_count"] >= 15
    assert parsed["rules"][0]["comment"] == "My Chase Bow"
    assert parsed["rules"][0]["custom_sound"] == "bow.wav"

    # 4) Download .filter & .zip with .bat installer
    f_dl = client.post("/api/workshop/filter/export", json={**cfg, "format": "filter"})
    assert f_dl.status_code == 200 and b"WaystoneTier" in f_dl.content
    z_dl = client.post("/api/workshop/filter/export", json={**cfg, "format": "zip"})
    assert z_dl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z_dl.content)) as zf:
        names = zf.namelist()
        assert any(n.endswith(".filter") for n in names)
        assert "install_filter.ps1" in names
        assert "一键安装过滤器.bat" in names
        assert b"chcp 65001" not in zf.read("一键安装过滤器.bat")
        assert "安装说明.txt" in names


def test_localization_userscript_json_and_client_patch_zip():
    payload = {
        "mode": "zh_cn_slang",
        "scopes": ["currency", "uniques", "skills", "bases", "ui"],
        "custom_overrides": {"Divine Orb": "神圣石 [我的大D]"},
        "font_name": "HarmonyOS Sans SC",
    }
    prev = client.post("/api/workshop/i18n/preview", json=payload).json()
    assert prev["ok"] is True and prev["entry_count"] >= 2000 and prev["custom_count"] == 1

    us = client.post("/api/workshop/i18n/export", json={**payload, "format": "userscript"})
    assert us.status_code == 200
    us_txt = us.content.decode("utf-8")
    assert "==UserScript==" in us_txt and "神圣石 [我的大D]" in us_txt and "pathofexile.com/trade2" in us_txt

    js = client.post("/api/workshop/i18n/export", json={**payload, "format": "glossary_json"})
    assert js.status_code == 200
    g = json.loads(js.content.decode("utf-8"))
    assert g["Divine Orb"] == "神圣石 [我的大D]"

    zp = client.post("/api/workshop/i18n/export", json={**payload, "format": "client_patch_zip"})
    assert zp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zp.content)) as zf:
        names = set(zf.namelist())
        assert {"patch_manifest.json", "custom_glossary.json", "custom_glossary.tsv", "poe2lab_trade_i18n.user.js", "README_安装与风险说明.txt"} <= names


def test_regex_ini_and_utility_patch_bundle():
    # Regex CN & EN within 250 chars
    rg_cn = client.post("/api/workshop/patch/regex", json={
        "server_lang": "cn_zh",
        "avoid_ids": ["no_regen", "minus_max_res", "ele_pen"],
        "want_ids": ["high_rarity"],
        "gear_ids": ["ms_boots"],
    }).json()
    assert rg_cn["ok"] is True and rg_cn["within_limit"] is True
    assert '"!无法回复|最大元素抗性|穿透"' in rg_cn["regex"]

    rg_en = client.post("/api/workshop/patch/regex", json={
        "server_lang": "global_en",
        "avoid_ids": ["no_regen", "ele_pen"],
        "want_ids": ["pack_size"],
    }).json()
    assert '"!cannot reg|penetrates"' in rg_en["regex"]

    # INI export ZIP with backup + merge + restore scripts
    ini_zip = client.post("/api/workshop/patch/ini/export", json={
        "preset": "fps_turbo",
        "realm": "global",
        "values": {"frame_cap": "120"},
        "format": "zip",
    })
    assert ini_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(ini_zip.content)) as zf:
        names = set(zf.namelist())
        assert {"poe2_config_patch.ini", "merge_ini.ps1", "restore_ini.ps1", "安全合并写入配置.bat", "一键还原原配置.bat"} <= names
        assert "frame_cap=120" in zf.read("poe2_config_patch.ini").decode("utf-8")
        assert b"chcp 65001" not in zf.read("安全合并写入配置.bat")

    # Combined Utility Patch Bundle ZIP
    bnd_zip = client.post("/api/workshop/patch/bundle/export", json={
        "realm": "cn",
        "enable_danger_red": True,
        "enable_price_tags": True,
        "min_price_ex": 10.0,
        "avoid_ids": ["no_regen", "minus_max_res"],
        "include_ini": True,
        "regex_cfg": {"server_lang": "cn_zh", "avoid_ids": ["no_regen"]},
    })
    assert bnd_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(bnd_zip.content)) as zf:
        names = set(zf.namelist())
        assert {"danger_mod_highlights.json", "live_price_annotations.json", "font_and_theme.json", "poe2_config_patch.ini", "waystone_regex.txt"} <= names
        prices = json.loads(zf.read("live_price_annotations.json").decode("utf-8"))
        assert len(prices) >= 20


def test_workshop_guides_filter_autofix_and_error_diagnosis():
    cat = client.get("/api/workshop/catalog").json()
    assert set(cat.get("guides", {}).keys()) == {"filter", "i18n", "patch"}
    for k in ("filter", "i18n", "patch"):
        assert len(cat["guides"][k]["steps"]) >= 3

    broken = '\ufeffShow\n    Class == "Tablets" "Currency"\n    MapTier >= 12\n    LinkedSockets >= 5\n    SetFontSize 99\n'
    v = client.post("/api/workshop/filter/validate", json={"raw_text": broken}).json()
    assert v["ok"] and not v["valid"] and v["error_count"] >= 4 and v["auto_fixed_count"] >= 4
    v2 = client.post("/api/workshop/filter/validate", json={"raw_text": v["fixed_text"]}).json()
    assert v2["valid"] and v2["error_count"] == 0

    diag = client.post("/api/workshop/diagnose", json={
        "category": "filter",
        "error_text": 'Line 2: Invalid Class name "Tablets"',
        "filter_text": broken,
        "use_ai": True,
    }).json()
    assert diag["ok"] is True
    assert diag["local"]["matched_count"] >= 1
    assert diag["local"]["filter_audit"]["auto_fixed_count"] >= 4
    assert ">>    2 |" in diag["local"]["line_snippet"]
    # Guest gets instant local diagnosis + login_required prompt for AI deep mode
    assert diag["ai_status"] == "login_required"
    assert diag["chat_handoff_prompt"]

    diag_dll = client.post("/api/workshop/diagnose", json={
        "category": "i18n",
        "error_text": "拖入 Bundles2\\_.index.bin 到 PoeChinese3 提示缺少 oo2core_9_win64.dll",
        "use_ai": False,
    }).json()
    assert any(r["id"] == "i18n_oo2core_missing" for r in diag_dll["local"]["matched_rules"])
