"""Read the packaged version without importing the desktop updater."""
from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parents[1] / "VERSION"


def get_local_version() -> str:
    if VERSION_FILE.exists():
        version = VERSION_FILE.read_text(encoding="utf-8").strip()
        if version:
            return version.lstrip("vV")
    return "0.1.0"
