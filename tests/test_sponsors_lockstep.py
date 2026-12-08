"""The sponsor roster lives in SPONSORS.md, README.md and the in-app config; they must agree."""
from __future__ import annotations

from pathlib import Path
import re

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _ROOT / "electron" / "src" / "shared" / "config" / "sponsors.js"


def test_clean_personal_build_has_no_third_party_sponsor_ads() -> None:
    cfg = _CONFIG.read_text(encoding="utf-8")
    assert "export const SPONSORS = [];" in cfg
    assert "ruanhou23/-kenstudiovoicerust" in cfg

    tiers_match = re.search(r"export const SPONSOR_TIERS = \[([^\]]*)\]", cfg)
    assert tiers_match is not None
    tiers = re.findall(r"'([^']+)'", tiers_match.group(1))
    assert tiers == ["strategic", "partner", "supporter", "backer"]

    sponsors_md = (_ROOT / "SPONSORS.md").read_text(encoding="utf-8")
    assert "## Current sponsors" in sponsors_md
    for removed_ad in ("OpenGTM", "Opal", "Supermetry", "spicrawl.com"):
        assert removed_ad not in sponsors_md
        assert removed_ad not in (_ROOT / "README.md").read_text(encoding="utf-8")
