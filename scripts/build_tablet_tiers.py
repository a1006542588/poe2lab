"""Run `python -m scripts.build_tablet_tiers` after changing tablet stat definitions."""
import json
from pathlib import Path

from server.tablet_market import TABLET_KINDS, _EXCLUSIVE_TABLET_STATS, _SHARED_TABLET_STATS

DEST = Path(__file__).resolve().parents[1] / "desktop_tauri/src-tauri/src/market_client/tablet_tiers.json"


def render() -> str:
    definitions = {"shared": _SHARED_TABLET_STATS, **{k: _EXCLUSIVE_TABLET_STATS[k] for k in TABLET_KINDS}}
    tiers = {kind: {sid: tier for sid, _, _, tier, _ in rows} for kind, rows in definitions.items()}
    return json.dumps(tiers, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    DEST.write_text(render(), encoding="utf-8", newline="\n")
