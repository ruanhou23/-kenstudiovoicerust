# kenstudiovoicerust — License & Copyright Notice

## Abbreviation

AGPL-3.0-only

## Copyright & Maintainer

- **Copyright (C) 2026 Ken (ruanhou23) `<ruanhou23@users.noreply.github.com>`**
  Maintainer and copyright holder of `kenstudiovoicerust`
  (<https://github.com/ruanhou23/-kenstudiovoicerust>), including the native
  Rust PyO3 acceleration crates (`rust/text-rs`, `rust/voice-design-rs`,
  `rust/ssml-lite-rs`, `rust/dub-qc-rs`), the local-first Pro Studio production
  suite (`backend/services/pro_studio.py`, `backend/api/routers/pro_studio.py`,
  `electron/src/renderer/src/features/pro/`), and project modifications.
- **Upstream Application Notice**: Portions derived from VoiceStudio are
  Copyright 2024-present Palash Debnath and VoiceStudio contributors under
  `AGPL-3.0-only`.

## Notice

`kenstudiovoicerust` is **free and open-source software, licensed under the GNU
Affero General Public License, Version 3 (`AGPL-3.0-only`)**. You are free to
use, copy, modify, and redistribute it, **including commercial and internal
business use** of the application itself. All 5 Pro Studio production stations
are unlocked directly inside this open-source codebase. Model weights,
tokenizers, and other third-party assets retain their own terms; this
application license does not grant or summarize rights under those separate
terms.

Because this is the **Affero** GPL, one additional obligation applies: if you
modify `kenstudiovoicerust` and make that modified version available to others
over a network, you must also offer those users the complete corresponding
source code of your modified version under these same AGPL-3.0 terms. See the
full binding text in [`LICENSE`](LICENSE) and the authorship certificate in
[`COPYRIGHT`](COPYRIGHT).

### Scope

These terms cover the `kenstudiovoicerust` application — the Electron desktop
and web app (`electron/`), its native desktop helper (`native/`), the Rust
PyO3 acceleration modules (`rust/`), the FastAPI backend (`backend/`), the
unified command package (`cli/`), and supporting build / packaging files
(`scripts/`, `deploy/`). Electron components adapted from T3 Code keep their
MIT notice in `electron/T3CODE-LICENSE.txt`.

The bundled `omnivoice/` Python package — the underlying TTS model by Han Zhu —
is **separately licensed under Apache License 2.0** by its upstream authors and
is not relicensed here (with native Rust bridge hooks in `rust/` licensed under
`AGPL-3.0-only`). Apache License 2.0 is compatible with, and may be combined
under, the GNU AGPL-3.0. See `pyproject.toml`.

Downloaded model weights are not relicensed by `kenstudiovoicerust`. The
default `k2-fsa/OmniVoice` model card identifies its code as Apache-2.0 and
pretrained weights as CC-BY-NC. Its `audio_tokenizer/LICENSE` contains separate
Boson Higgs Audio 2 and Meta Llama community terms.

The maintained About panel displays application copyright, `AGPL-3.0-only`
licensing, selected model credits, and required literal Higgs Audio and Llama
attribution text. See [model credit sources](docs/model-credits.md) for
evidence and remaining gaps.

The [model licence records](backend/config/model_licenses.json) distinguish
inspected non-commercial terms from unreviewed upstream metadata. The Pro
Studio Preflight QC station also audits selected model tags against these
records before commercial client delivery.

Third-party dependencies retain their own licenses. See `bun.lock`, `uv.lock`,
`rust/*/Cargo.lock`, and `native/desktop-bridge/Cargo.lock` for the resolved
set.

### Reference

The full canonical text of the GNU Affero General Public License, Version 3 is
reproduced verbatim in [`LICENSE`](LICENSE). The authoritative copy lives at
<https://www.gnu.org/licenses/agpl-3.0.txt>.

> **Why this notice is a separate file:** `LICENSE` must contain the verbatim
> AGPL-3.0 text and nothing else, so GitHub's license detection (and automated
> license scanners) identify the repository cleanly as `AGPL-3.0-only`.
