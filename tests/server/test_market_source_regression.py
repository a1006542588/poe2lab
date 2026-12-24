"""Local fixtures only; no external requests or writes to application caches."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server import poe_ninja as market
from server import tablet_market as tablets


class MarketSourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        patches = patch.multiple(
            market, CACHE_PATH=root / "global.json", CN_CACHE_PATH=root / "cn.json",
            _MEM_CACHE=None, _CN_MEM_CACHE=None,
            EXCHANGE_TYPES=[("Currency", "通货")], STASH_ITEM_TYPES=[],
        )
        patches.start()
        self.addCleanup(patches.stop)
        self.override = root / "tablets.json"

    def refresh(self, payload, league="Sample", second=None):
        def fake_get(url, **kwargs):
            if "index-state" in url:
                return {}
            if "type=PrecursorTablets" in url:
                return second
            return payload

        with patch.object(market, "_http_get_json", side_effect=fake_get) as requests:
            result = market.refresh_poe_ninja_cache(league=league)
            self.assertTrue(all(c.args[0].startswith("https://poe.ninja/") for c in requests.call_args_list))
            return result

    def test_primary_units_and_stash_rates(self):
        for primary, rates, value in [
            ("exalted", {"divine": 0.025, "chaos": 0.5}, 10),
            ("divine", {"exalted": 40, "chaos": 20}, 0.25),
        ]:
            snap = self.refresh({"core": {"primary": primary, "rates": rates},
                                 "lines": [{"id": "test", "primaryValue": value}]})
            item = next(it for it in snap["items"] if it["id"] == "test")
            self.assertEqual((item["divine"], item["exalted"], item["chaos"]), (0.25, 10, 5))
        market.STASH_ITEM_TYPES = [("PrecursorTablets", "先驱碑牌")]
        snap = self.refresh({
            "core": {"primary": "divine", "rates": {"exalted": 40}},
            "lines": [{"id": "test", "primaryValue": "NaN"}, {"id": "test", "primaryValue": 0.5}],
        }, second={
            "core": {"primary": "divine", "rates": {"chaos": 20}},
            "lines": [{"name": "Breach Tablet", "primaryValue": 10, "variant": "Magic"},
                      {"name": "Breach Tablet", "primaryValue": 0.2, "variant": "Normal"}],
        })
        self.assertEqual(next(it["chaos"] for it in snap["items"] if it["id"] == "test"), 10)
        data = tablets.build_tablet_market_payload(override_path=self.override)
        self.assertEqual(data["base_prices"]["Breach"]["exalted"], 8)
        self.assertTrue(all(q["estimated"] for q in data["affix_prices"]["Breach"].values()))

    def test_missing_quotes_preserve_original_timestamp_and_never_cross_leagues(self):
        payload = {"core": {"primary": "divine", "rates": {"exalted": 40, "chaos": 20}},
                   "lines": [{"id": str(i), "primaryValue": i + 1} for i in range(25)]}
        with patch("server.poe_ninja.time.time", return_value=1000):
            first = self.refresh(payload)
        missing = payload["lines"].pop()["id"]
        partial = self.refresh(payload)
        self.assertEqual(partial["cached_item_count"], 1)
        old_item = next(it for it in partial["items"] if it["id"] == missing)
        self.assertEqual(old_item["updated_at"], first["updated_at_iso"])
        self.assertTrue(old_item["stale"])
        cached = self.refresh({})
        self.assertEqual(cached["updated_at"], partial["updated_at"])
        self.assertTrue(cached["stale"])
        self.assertNotIn(missing, {it["id"] for it in self.refresh(payload, league="Other")["items"]})

    def test_no_synthetic_quotes_when_upstream_is_empty(self):
        with self.assertRaises(ValueError):
            self.refresh({"lines": []})
        self.assertFalse(market.CACHE_PATH.exists())
        snap = market._localize_cached_items({"items": [{"price_source": "poe2scout"}]})
        self.assertEqual(snap["items"], [])

    def test_incomplete_new_league_cannot_replace_complete_snapshot(self):
        index = {"economyLeagues": [{"name": "Standard"}],
                 "oldEconomyLeagues": [{"name": "Expired", "indexed": True}]}
        self.assertEqual(market._pick_default_league(index)[0], "Standard")
        payload = {"core": {"primary": "divine", "rates": {"exalted": 40, "chaos": 20}},
                   "lines": [{"id": str(i), "primaryValue": i + 1} for i in range(25)]}
        first = self.refresh(payload)
        raw = market.CACHE_PATH.read_bytes()
        with self.assertRaises(ValueError):
            self.refresh({**payload, "lines": payload["lines"][:1]}, league="New")
        self.assertEqual(market.CACHE_PATH.read_bytes(), raw)
        self.assertEqual(market.load_poe_ninja_cache(), first)

    def test_partial_exalted_primary_tablets_and_old_currency_quotes(self):
        market.STASH_ITEM_TYPES = [("PrecursorTablets", "先驱碑牌")]
        payload = {"core": {"primary": "divine", "rates": {"exalted": 40, "chaos": 20}},
                   "lines": [{"id": str(i), "primaryValue": i + 1} for i in range(25)]}
        self.refresh(payload, second={
            "core": {"primary": "exalted"},
            "lines": [{"name": "Breach Tablet", "primaryValue": 12}],
        })
        payload["core"]["rates"]["exalted"] = 80
        self.refresh(payload)
        old = tablets.build_tablet_market_payload(override_path=self.override)["base_prices"]["Breach"]
        self.assertTrue(old["stale"])
        self.assertEqual((old["divine"], old["exalted"]), (0.3, 12))

    def test_cn_host_is_allowlisted_and_tablet_quotes_are_realm_local(self):
        with patch.object(tablets, "load_poe_ninja_cache", side_effect=AssertionError("wrong realm")):
            empty = tablets.build_tablet_market_payload("cn", override_path=self.override)
            self.assertEqual(empty["updated_at"], "")
            self.assertEqual(empty["rates"]["divine_to_exalted"], 0)
            for host in ["poecurrency.top", "other.example"]:
                result = market.save_cn_market_cache({
                    "source_host": host,
                    "rates": {"divine_to_exalted": 18, "divine_to_chaos": 3},
                    "items": [{"name_en": "Breach Tablet", "exalted": 9},
                              {"name_en": "Ritual Tablet", "chaos": 6}],
                })
                self.assertEqual(result["items"][0]["chaos"], 1.5)
                self.assertEqual(result["items"][1]["exalted"], 36)
                self.assertEqual(result["source_host"], "poecurrency.top" if host == "poecurrency.top" else "")
            self.override.write_text(json.dumps({"cn": {"Breach": {"test": {"magic_div": 2}}}}))
            data = tablets.build_tablet_market_payload("cn", override_path=self.override)
            self.assertEqual(data["base_prices"]["Breach"]["exalted"], 9)
            self.assertTrue(data["base_prices"]["Temple"]["estimated"])
            self.assertTrue(data["affix_prices"]["Breach"]["test"]["estimated"])
            with patch.object(tablets, "_TABLET_MARKET_CACHE", {}):
                self.assertEqual(tablets.get_tablet_market_snapshot("cn")["base_prices"]["Breach"]["exalted"], 9)


if __name__ == "__main__":
    unittest.main()
