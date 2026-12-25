"""Build the offline Trade2 ID -> tablet stat bridge from a local English CSD.

Run `python -m scripts.build_tablet_stat_ids [extracted_tablet.csd]`.
Only the generated IDs are shipped, never the extracted game strings.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re


DESKTOP = Path(__file__).resolve().parents[1] / "desktop_tauri"
CLIENT = DESKTOP / "src-tauri/src/market_client"
CSD = (DESKTOP / "target/font-regression/stable-84/data/statdescriptions/poe2lab"
       / "expedition_tablet_stat_descriptions.csd")
TRADE = DESKTOP / "src-tauri/resources/trade2_stats_map.json"
DEST = CLIENT / "tablet_stat_ids.json"
CHECKS = {
    "explicit.stat_779964546": "map_expedition_twinned_elites_surpassing_chance_%",
    "explicit.stat_1083387327": "expedition_monsters_logbook_chance_+%",
}


def key(text: str) -> str:
    # Strip link markup only. Keep literal signs, counts, suffixes and word order.
    text = re.sub(r"\[(?:[^][|]+\|)?([^][|]+)\]", r"\1", text)
    # The :+d sign is part of the numeric formatter, unlike a literal +{0}.
    text = re.sub(r"\{0(?::\+d)?\}", "#", text)
    return " ".join(text.casefold().split())


def build(csd: str, trade: list[dict], allowed: set[str]) -> dict[str, str]:
    texts = defaultdict(set)
    negative = set()
    for block in re.split(r"(?m)^description[ \t]*\r?\n", csd)[1:]:
        lines = block.strip().splitlines()
        header = lines[0].split()
        if len(header) != 2 or header[0] != "1":
            continue
        # The first counted section is English. Do not match translated labels
        # or injected prices in subsequent language sections.
        for line in lines[2:2 + int(lines[1])]:
            rule, text, flags = line.strip().split('"')
            name = key(text)
            if ("-" in rule or "negate" in flags or
                    re.search(r"\b(?:less|reduced|decreased|fewer|slower|lower)\b|[-−]#", name)):
                negative.add(name)
            elif re.fullmatch(r"#|[1-9]\d*(?:\|(?:#|[1-9]\d*))?", rule.strip()):
                texts[name].add(header[1])

    forward, reverse = defaultdict(set), defaultdict(set)
    blocked = set()
    for row in trade:
        trade_id = row["id"]
        if row["t"] != "explicit" or not re.fullmatch(r"explicit\.stat_\d+", trade_id):
            continue
        name = key(row["en"])
        if name in negative:
            blocked.add(trade_id)
        for stat in texts.get(name, ()):
            forward[trade_id].add(stat)
            reverse[stat].add(trade_id)

    # Resolve collisions across the entire CSD *before* restricting to tiers.
    # Multiple aliases for the same pair are fine, multiple IDs are not.
    return {
        trade_id: stat for trade_id, stats in forward.items()
        if len(stats) == 1 and trade_id not in blocked
        for stat in stats if stat in allowed and len(reverse[stat]) == 1
    }


def render(csd: Path = CSD) -> str:
    tiers = json.loads((CLIENT / "tablet_tiers.json").read_text(encoding="utf-8"))
    allowed = {stat for group in tiers.values() for stat in group}
    trade = json.loads(TRADE.read_text(encoding="utf-8"))
    mapping = build(csd.read_text(encoding="utf-16"), trade, allowed)
    for trade_id, stat in CHECKS.items():
        if mapping.get(trade_id) != stat:
            raise ValueError(f"unexpected Expedition mapping for {trade_id}: {mapping.get(trade_id)}")
    return json.dumps(mapping, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csd", nargs="?", type=Path, default=CSD)
    output = render(parser.parse_args().csd)
    DEST.write_text(output, encoding="utf-8", newline="\n")
    print(f"{len(json.loads(output))} unique Trade2 stat IDs -> {DEST}")
