# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>

"""Verify repository copyright certificate, AGPL-3.0-only license, and SPDX headers."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_root_license_and_copyright_certificate_exist() -> None:
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in license_text
    assert "Version 3, 19 November 2007" in license_text

    copyright_cert = (ROOT / "COPYRIGHT").read_text(encoding="utf-8")
    assert "SPDX-License-Identifier: AGPL-3.0-only" in copyright_cert
    assert "Copyright (C) 2026 Ken (ruanhou23)" in copyright_cert
    assert "https://github.com/ruanhou23/-kenstudiovoicerust" in copyright_cert

    notice = (ROOT / "LICENSE-NOTICE.md").read_text(encoding="utf-8")
    assert "AGPL-3.0-only" in notice
    assert "Ken (ruanhou23)" in notice


def test_manifests_and_rust_crates_declare_agpl_and_author() -> None:
    root_pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert root_pkg["license"] == "AGPL-3.0-only"
    assert "Ken (ruanhou23)" in root_pkg["author"]

    elec_pkg = json.loads((ROOT / "electron" / "package.json").read_text(encoding="utf-8"))
    assert elec_pkg["license"] == "AGPL-3.0-only"
    assert elec_pkg["author"]["name"] == "Ken (ruanhou23)"

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'license = "AGPL-3.0-only"' in pyproject
    assert 'name = "Ken (ruanhou23)"' in pyproject

    for crate in ("text-rs", "voice-design-rs", "ssml-lite-rs", "dub-qc-rs"):
        cargo_toml = (ROOT / "rust" / crate / "Cargo.toml").read_text(encoding="utf-8")
        assert 'license = "AGPL-3.0-only"' in cargo_toml
        assert "Ken (ruanhou23)" in cargo_toml
        lib_rs = (ROOT / "rust" / crate / "src" / "lib.rs").read_text(encoding="utf-8")
        assert "SPDX-License-Identifier: AGPL-3.0-only" in lib_rs
