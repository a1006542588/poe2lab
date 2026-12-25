"""Offline identity contracts. Do not initialise market clients or refresh caches."""
import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]
TAURI = ROOT / "desktop_tauri" / "src-tauri"


def server_specs():
    # Read only the data declarations, without importing engine.agent.
    tree = ast.parse((ROOT / "server/tablet_market.py").read_text(encoding="utf-8"))
    names = {"TABLET_KINDS", "TABLET_BASE_SPECS", "UNIQUE_TABLET_SPECS"}
    return {
        stmt.target.id: ast.literal_eval(stmt.value)
        for stmt in tree.body
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
        and stmt.target.id in names
    }


def rust_rows(source, name):
    # These constants contain only literal tuples, also valid Python literals.
    match = re.search(rf"\bconst {name}\s*:[^=]*=\s*&?(\[.*?\]);", source, re.S)
    if not match:
        raise AssertionError(f"missing Rust catalog: {name}")
    return ast.literal_eval(match[1])


def workshop(rows):
    """Run the actual TypeScript matcher on each row separately (no coalescing)."""
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("Node with TypeScript support required")
    script = """
        import {readFileSync} from 'node:fs';
        import {ICON_BASES, iconQuotes} from './iconPricing.ts';
        import {ITEMS} from './itemIconOptions.ts';
        const rows = JSON.parse(readFileSync(0, 'utf8'));
        const matches = rows.map(row => [...iconQuotes([row]).keys()]);
        console.log(JSON.stringify({items: ITEMS, bases: ICON_BASES, matches}));
    """
    result = subprocess.run(
        [node, "--experimental-strip-types", "--input-type=module", "-e", script],
        cwd=ROOT / "desktop_tauri/src/pages/workshop",
        input=json.dumps(rows), capture_output=True, encoding="utf-8", timeout=20,
    )
    if result.returncode and "bad option: --experimental-strip-types" in result.stderr:
        raise unittest.SkipTest("Node >= 22.6 required")
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


class CatalogContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = server_specs()
        cls.rust = (TAURI / "src/market_client/map_types.rs").read_text(encoding="utf-8")
        cls.tablets = rust_rows(cls.rust, "TABLETS")
        cls.uniques = rust_rows(cls.rust, "UNIQUE")

    def test_native_and_legacy_tablet_names(self):
        bases = self.specs["TABLET_BASE_SPECS"]
        self.assertEqual(len(bases), 8)
        self.assertCountEqual(bases, self.specs["TABLET_KINDS"])
        self.assertCountEqual([r[0] for r in self.tablets], [v["name_en"] for v in bases.values()])
        for en, native, legacy in self.tablets:
            spec = bases[en.removesuffix(" Tablet")]
            self.assertEqual(native, spec["name_cn"])
            self.assertIn(legacy, spec["aliases"])

    def test_unique_market_and_price_scopes(self):
        priced = self.specs["UNIQUE_TABLET_SPECS"]
        self.assertEqual(len(priced), 9)
        shared = [(v["name_en"], v["name_cn"], v["base_kind"] + " Tablet") for v in priced]
        # The trade catalog also has two searchable names without a price icon.
        self.assertCountEqual(self.uniques, shared + [
            ("Forgotten By Time", "时光的埋没", "Expedition Tablet"),
            ("Anoint in Blood", "", "Irradiated Tablet"),
        ])

    def test_workshop_identities_and_alias_resolution(self):
        aliases, expected, artwork = [], [], {}

        def check(name, row, target):
            aliases.append(row)
            expected.append((name, target))

        for kind, spec in self.specs["TABLET_BASE_SPECS"].items():
            en = spec["name_en"]
            artwork[en] = ("Tablet", "tablet_" + kind.lower())
            for alias in (en, spec["name_cn"], *spec["aliases"]):
                check(alias, {"name_cn": alias}, en)
        priced = {v["name_en"] for v in self.specs["UNIQUE_TABLET_SPECS"]}
        for en, cn, base in self.uniques:
            target = en if en in priced else None
            if target:
                artwork[en] = ("Unique", artwork[base][1])
            # Even an unsupported unique sharing a base must not price the base.
            for alias in filter(None, (en, cn)):
                check(alias, {"name_en": base, "name_cn": alias, "category": "Unique"}, target)

        rust_client = (TAURI / "src/market_client.rs").read_text(encoding="utf-8")
        limits = re.search(r"\((\d+)\.\.=(\d+)\)\.contains\(&tier\)", rust_client)
        self.assertIsNotNone(limits)
        self.assertEqual(limits.groups(), ("1", "16"))
        cn_format = re.search(r'format!\("(引路石[^"]*\{tier\}[^"]*)"\)', self.rust)
        self.assertIsNotNone(cn_format)
        for tier in range(1, 17):
            en = f"Waystone (Tier {tier})"
            art = "t16" if tier == 16 else "red" if tier >= 11 else "yellow" if tier >= 6 else "white"
            artwork[en] = ("Waystone", "waystone_" + art)
            for alias in (en, cn_format[1].format(tier=tier), f"T{tier}", f"換界石（階級 {tier}）"):
                check(alias, {"name_en": alias}, en)
        for alias in ("T0", "T17", "T1.5", "Waystone (Tier 150)"):
            check(alias, {"name_en": alias}, None)

        data = workshop(aliases)
        ids = {row["name_en"]: row["id"] for row in data["bases"]}
        self.assertCountEqual([row["name_en"] for row in data["bases"]], list(artwork))
        self.assertEqual(len(set(ids.values())), len(artwork))
        # Price names and game icon IDs are different namespaces (e.g. Overseer/mapboss).
        bridge = (TAURI / "src/engines_bridge/icons.rs").read_text(encoding="utf-8")
        regular = re.search(r"for \(id, file, label, color, art\) in (\[.*?\])\s*\{", bridge, re.S)
        self.assertIsNotNone(regular)
        targets = {art.title() + " Tablet": "tablet_" + key
                   for key, _, _, _, art in ast.literal_eval(regular[1])}
        targets.update({en: "unique_" + file
                        for file, en, _, _ in rust_rows(bridge, "UNIQUE_TABLETS")})
        targets.update({f"Waystone (Tier {t})": f"waystone_{t}" for t in range(1, 17)})
        self.assertEqual(ids, targets)
        items = {r["id"]: r for r in data["items"] if r["group"] != "gem"}
        self.assertCountEqual(list(items), list(ids.values()))
        for row in data["bases"]:
            item = items[row["id"]]
            self.assertEqual((row["category"], item["paintedKey"]), artwork[row["name_en"]])
            self.assertEqual(item["group"], row["category"].lower())
            if item["group"] == "waystone":
                self.assertEqual(row["id"], "waystone_" + item["label"][1:])
                self.assertEqual(row["name_en"], f"Waystone (Tier {item['label'][1:]})")
        for (alias, target), matched in zip(expected, data["matches"], strict=True):
            self.assertEqual(matched, [ids[target]] if target else [], alias)


class RingRarityTests(unittest.TestCase):
    def test_raw_and_packed_ambiguity(self):
        raw = ROOT / "output/poe2_mods.jsonl"
        packed = TAURI / "resources/poe2_affix_catalog.json"
        if not raw.is_file() or not packed.is_file():
            self.skipTest("local raw and packed affix data required")
        families = {"ItemFoundRarityIncrease", "ItemFoundRarityIncreasePrefix"}
        source = []
        with raw.open(encoding="utf-8") as lines:
            for line in lines:
                row = json.loads(line)
                if row["category_slug"] == "Rings" and families.intersection(row["mod_family"]):
                    lo, hi = map(int, re.findall(r"\d+", row["text"]))
                    source.append((row["source"], row["affix_type"], row["name"],
                                   row["level"], lo, hi, tuple(row["mod_family"])))
        cat = json.loads(packed.read_text(encoding="utf-8"))
        rings = next(i for i, v in enumerate(cat["categories"]) if v["slug"] == "Rings")
        actual, candidates = [], {15: [], 16: []}
        for mod in cat["mods"]:
            if mod["c"] != rings or not families.intersection(mod.get("f", [])):
                continue
            [(lo, hi)] = mod["r"]
            identity = (cat["sources"][mod["s"]], cat["affix_types_cn"][mod["a"]], mod.get("n", ""))
            actual.append((*identity, mod["lv"], lo, hi, tuple(mod["f"])))
            for roll in candidates:
                if lo <= roll <= hi:
                    candidates[roll].append((*identity, mod.get("t")))
        self.assertCountEqual(actual, source)
        shared = [("基础", "后缀", "考古之", 1), ("精华", "后缀", "强效丰裕精华", 1)]
        self.assertCountEqual(candidates[15], shared + [
            ("基础", "前缀", "收藏家的", 2), ("被腐化", "被腐化", "", None),
        ])
        self.assertCountEqual(candidates[16], shared + [("基础", "前缀", "囤宝者的", 1)])
