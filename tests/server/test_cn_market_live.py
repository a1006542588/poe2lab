"""Offline source-contract regression tests; no production settings or caches."""
import io
import json
import os
import unittest
import urllib.error
from unittest.mock import patch

from server import cn_market as cn


def fixture():
    rows = [
        {"engname": "Divine Orb", "currency_unit": "Exalted Orb", "sell_avg_12h": 200},
        {"item_name": "混沌石", "currency_unit": "E", "sell_avg_12h": 10},
        {"item_name": "崇高石", "currency_unit": "e"},
        {
            "item_name": "样例", "currency_unit": "Div", "latest_buy1": 3,
            "latest_sell1": 1.5, "sell_avg_12h": 2, "latest_datetime": "2026-12-22T03:00:00Z",
            "sell_avg_ratio": "NaN",
        },
        {"item_name": "换算", "currency_unit": "混沌石", "latest_sell1": 4},
        {"item_name": "错误单位", "currency_unit": "other", "latest_sell1": 5},
    ]
    rows.extend({"item_name": f"通货{i}", "latest_buy1": 4, "anomaly_count": "?"} for i in range(20))
    return {"data": {"categories": [None, {"category_label": "通货仓库", "items": rows}]}}


class LiveMarketTests(unittest.TestCase):
    def test_source_label_requires_explicit_valid_base(self):
        for url in ["https://poecurrency.top", "https://API.POECURRENCY.TOP/v2"]:
            self.assertEqual(cn._cn_source_host(url), "poecurrency.top")
        for url in ["https://poecurrency.top.example.org", "https://notpoecurrency.top"]:
            self.assertEqual(cn._cn_source_host(url), "")
        for url in ["", "https://example.org@poecurrency.top", "https://poecurrency.top?key=bad"]:
            with self.assertRaises(ValueError):
                cn._cn_source_host(url)

    @patch.object(cn, "save_cn_market_cache", side_effect=lambda data: data)
    @patch.object(cn, "load_cn_market_cache", return_value={})
    @patch.object(cn, "_cn_live_api_get_json")
    def test_units_quotes_and_feed_time(self, get, load, save):
        get.return_value = fixture()
        snap = cn.refresh_cn_market_from_live_api(token="fixture", base_url="https://api.poecurrency.top")
        self.assertEqual(get.call_args.args[0], "/api/summary_validate?version=2")
        self.assertEqual(snap["source_host"], "poecurrency.top")
        self.assertEqual(snap["rates"]["divine_to_chaos"], 20)
        by_name = {row["name_cn"]: row for row in snap["items"]}
        self.assertNotIn("错误单位", by_name)
        row = by_name["样例"]
        self.assertEqual((row["divine"], row["chaos"], row["exalted"]), (2, 40, 400))
        self.assertEqual((row["buy1"], row["sell1"], row["listings"]), (3, 1.5, 0))
        self.assertEqual(row["latest_datetime"], "2026-12-22 11:00:00")
        self.assertEqual(by_name["换算"]["exalted"], 40)
        json.dumps(snap, allow_nan=False)
        self.assertNotIn("fixture", str(snap))
        load.assert_called_once_with()
        save.assert_called_once()

    @patch.object(cn, "save_cn_market_cache", side_effect=lambda data: data)
    @patch.object(cn, "load_cn_market_cache")
    @patch.object(cn, "_cn_live_api_get_json")
    def test_ocr_reference_uses_only_recent_same_provider_and_league(self, get, load, save):
        get.return_value = fixture()
        get.return_value["data"]["categories"][1]["items"].append({
            "item_name": "参考物品", "currency_unit": "d", "buy_avg_12h": 200,
        })
        prev = {
            "provider": "cn_live_api", "source_host": "poecurrency.top", "league": "CN",
            "updated_at": cn.time.time() - 60, "items": [{"name_cn": "参考物品", "divine": 2}],
        }
        for changes, expected in [
            ({}, 2), ({"provider": "qq_trade"}, 200), ({"source_host": ""}, 200),
            ({"league": "Other"}, 200), ({"updated_at": 1}, 200),
        ]:
            load.return_value = {**prev, **changes}
            snap = cn.refresh_cn_market_from_live_api(
                token="fixture", base_url="https://poecurrency.top", league="CN"
            )
            self.assertEqual(snap["items"][-1]["divine"], expected)

    @patch.object(cn, "save_cn_market_cache")
    @patch.object(cn, "load_cn_market_cache", return_value={})
    @patch.object(cn, "_cn_live_api_get_json")
    def test_invalid_feed_preserves_previous_snapshot(self, get, load, save):
        no_rate = fixture()
        del no_rate["data"]["categories"][1]["items"][1]
        for invalid in [None, [None, 1], {"data": [{}]}, no_rate]:
            get.return_value = invalid
            with self.assertRaises(RuntimeError):
                cn.refresh_cn_market_from_live_api(token="fixture", base_url="https://poecurrency.top")
        save.assert_not_called()

    def test_time_seconds_milliseconds_and_local_datetime(self):
        expected = cn._parse_cn_datetime("2026-12-22 16:11:02")
        for value in [1797927062, "1797927062000", "2026-12-22T08:11:02Z"]:
            self.assertEqual(cn._parse_cn_datetime(value), expected)

    @patch("urllib.request.urlopen")
    def test_error_does_not_publish_endpoint_or_credential(self, request):
        request.side_effect = urllib.error.HTTPError(
            "https://private.invalid", 401, "denied", {}, io.BytesIO(b"fixture value")
        )
        with self.assertRaises(cn.CNAuthExpiredError) as exc:
            cn._cn_live_api_get_json("/test", token="fixture", base_url="https://private.invalid")
        self.assertNotIn("fixture", str(exc.exception))
        self.assertNotIn("private", str(exc.exception))
        self.assertIn("401", str(exc.exception))

    @patch.object(cn, "_TOKEN_CHECK_CACHE", {})
    @patch.object(cn, "_cn_live_api_get_json", side_effect=[{"valid": True}, {"valid": "false"}])
    def test_token_status_never_crosses_providers(self, get):
        self.assertTrue(cn.check_cn_market_api_token("fixture", base_url="https://one.invalid")["valid"])
        self.assertEqual(get.call_args.args[0], "/api/check-token")
        self.assertEqual(get.call_args.kwargs["token"], "fixture")
        self.assertFalse(cn.check_cn_market_api_token("fixture", base_url="https://two.invalid")["valid"])

    @patch.dict(os.environ, {"CN_MARKET_ALLOW_PUBLIC": "1"})
    @patch.object(cn, "get_cn_market_api_token", return_value="")
    @patch.object(cn, "get_cn_market_api_base", return_value="")
    @patch.object(cn, "save_cn_market_cache", side_effect=lambda data: data)
    @patch.object(cn, "load_cn_market_cache", return_value={})
    @patch.object(cn, "_cn_live_api_get_json")
    def test_anonymous_summary_is_opt_in_not_a_downgrade_on_auth_error(self, get, load, save, base, token):
        data = fixture()
        rows = data["data"]["categories"][1]["items"]
        for row in rows:
            row["latest_datetime"] = cn.time.time()
        rows[2]["latest_datetime"] = ""
        rows[3]["error"] = True
        rows[4]["latest_datetime"] = cn.time.time() - 90000
        get.return_value = data
        snap = cn.refresh_cn_market_cache()
        self.assertEqual(get.call_args.args, ("/api/summary?version=2",))
        self.assertEqual(get.call_args.kwargs["base_url"], "https://poecurrency.top")
        self.assertEqual(get.call_args.kwargs["token"], "")
        self.assertEqual(snap["source_mode"], "public")
        names = {row["name_cn"] for row in snap["items"]}
        self.assertIn("崇高石", names)
        self.assertTrue({"样例", "换算"}.isdisjoint(names))
        with self.assertRaises(ValueError):
            cn.refresh_cn_market_from_live_api(base_url="https://private.invalid")
        get.side_effect = cn.CNAuthExpiredError("invalid")
        with self.assertRaises(cn.CNAuthExpiredError):
            cn.refresh_cn_market_from_live_api(token="fixture", base_url="https://poecurrency.top")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args.args, ("/api/summary_validate?version=2",))
        save.assert_called_once()
