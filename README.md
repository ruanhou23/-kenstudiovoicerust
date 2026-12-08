<div align="center">
  <h1><sub><img src="docs/logo.png" alt="kenstudiovoicerust logo" width="36" height="36" /></sub> kenstudiovoicerust</h1>
  <p><strong>Local-First AI Voice Studio · Rust PyO3 Accelerated · Unlocked Pro Production Console</strong></p>
  <p>
    <a href="https://github.com/ruanhou23/-kenstudiovoicerust"><img src="https://img.shields.io/badge/Maintainer-Ken%20(ruanhou23)-18181b?style=flat-square&logo=github" alt="Maintainer: Ken (ruanhou23)" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0--only-0f766e?style=flat-square" alt="License: AGPL-3.0-only" /></a>
    <a href="COPYRIGHT"><img src="https://img.shields.io/badge/Copyright-%C2%A9%202026%20Ken-27272a?style=flat-square" alt="Copyright 2026 Ken" /></a>
    <img src="https://img.shields.io/badge/Rust-PyO3%20Native-b45309?style=flat-square&logo=rust" alt="Rust PyO3" />
    <img src="https://img.shields.io/badge/Pro%20Studio-Unlocked%20100%25-059669?style=flat-square" alt="Pro Studio Unlocked" />
  </p>
</div>

---

## Giới thiệu (Overview)

**kenstudiovoicerust** là phòng thu giọng nói AI chạy hoàn toàn cục bộ (**100% Local-First**) do **Ken ([`@ruanhou23`](https://github.com/ruanhou23))** phát triển và tùy biến, tập trung vào tốc độ xử lý gốc bằng **Rust (PyO3)** và mở khóa trọn bộ quy trình sản xuất **Pro Studio** ngay trong mã nguồn mở — không tài khoản đám mây, không khóa kích hoạt (DRM-free), không gửi dữ liệu âm thanh ra ngoài.

Ứng dụng hỗ trợ nhân bản giọng nói (**Voice Cloning**), thiết kế giọng từ mô tả (**Voice Design**), lồng tiếng video khớp thời gian (**Video Dubbing**), nhập liệu giọng nói thời gian thực (**Dictation Widget**), tách nhạc nền (**Vocal Isolation**), phân tách người nói (**Speaker Diarization**), dựng truyện & sách nói đa nhân vật, hàng đợi hàng loạt (**Batch Queue**), **MCP Server** và đóng dấu âm thanh (**AI Watermark**) trên hơn 600 ngôn ngữ.

> Xem danh mục đầy đủ các tính năng và toàn bộ engine TTS / ASR được hỗ trợ tại **[Feature Catalog](docs/feature-catalog.md)**.

---

## Điểm nổi bật của bản nâng cấp `kenstudiovoicerust`

### 1. Tăng tốc đường nóng bằng 4 Crate Rust gốc (`rust/`)

Các khâu xử lý văn bản, chuẩn hóa ngữ âm, phân tích thẻ SSML và chấm điểm chất lượng lồng tiếng được chuyển đổi sang **Rust (Edition 2024 + PyO3 `abi3`)**, biên dịch trực tiếp thành thư viện gốc với độ chính xác 100% so với chuẩn tham chiếu:

| Crate Rust | Module tích hợp | Chức năng chính | Hiệu năng thực tế |
| :--- | :--- | :--- | :--- |
| `rust/text-rs` | `omnivoice/utils/text.py` | Chuẩn hóa đa ngôn ngữ, chia đoạn câu & lọc ký tự TTS | **Nhanh hơn ~2.2×** |
| `rust/voice-design-rs` | `omnivoice/utils/voice_design.py` | Phân tích thuộc tính giọng & tổng hợp prompt thiết kế giọng | **Nhanh hơn ~3.7×** |
| `rust/ssml-lite-rs` | `backend/services/ssml_lite.py` | Trình biên dịch thẻ SSML-lite, ngắt nghỉ & điều phối cao độ/tốc độ | **Nhanh hơn ~8.0× – 13×** |
| `rust/dub-qc-rs` | `backend/services/dub_qc.py` | Tính khoảng cách Levenshtein & tỷ lệ lỗi từ (**Word Error Rate - WER**) | **Nhanh hơn ~2.7×** |

### 2. Mở khóa trọn bộ 5 Trạm Sản Xuất Pro Studio (`/pro`)

Thay vì khóa sau bản thương mại riêng, toàn bộ 5 công cụ điều phối sản xuất chuyên nghiệp được tích hợp trực tiếp vào SQLite, FastAPI (`/pro/*`) và giao diện điều khiển 5 tab:

1. **Remote GPU Workers**: Kết nối nhiều máy chủ GPU `kenstudiovoicerust` qua LAN / Tailscale / Server, đo độ trễ `/health`, tên GPU & VRAM, và chia tải kịch bản TTS nhiều dòng song song qua `/v1/audio/speech`.
2. **Batch Automation Memory & Reports**: Lưu quy tắc thư mục và mẫu đặt tên định sẵn (`{project}_{index:03d}_{voice}_{lang}.wav`) chống lỗi đường dẫn, xem trước tên file, tự động tổng hợp báo cáo lô xuất ra `CSV`, `Markdown`, `JSON`.
3. **Approved Revision Vault**: Lưu trữ bất biến từng phiên bản bản thu (`v1`, `v2`, ...) kèm mã băm `SHA-256`, tần số mẫu, ghi chú đạo diễn, đánh dấu **Approved**, khôi phục về lịch sử thu và **So sánh A/B** hai phiên bản (đo độ lệch kịch bản WER bằng nhân Rust `dub-qc-rs` + nghe đối chiếu song song).
4. **Project Preflight QC**: Trạm kiểm định chất lượng trước bàn giao (0–100%) — tự động phát hiện file WAV thiếu/hỏng, lệch tần số mẫu (`Hz`), vỡ tiếng (peak clipping), câm tiếng (silence), trùng tên file xuất và cảnh báo mô hình phi thương mại (`CC-BY-NC` / `Llama` / `Higgs`) dựa trên [danh mục giấy phép mô hình](docs/licensing/model-inventory.md).
5. **Complete Delivery Packager**: Đóng gói 1 chạm ra file `.zip` bàn giao hoàn chỉnh gồm `audio/*.wav`, phụ đề đồng bộ `captions/captions.srt` & `captions/captions.vtt`, `DELIVERY_NOTES.md` và `MANIFEST.json` kèm checksum `SHA-256`.

---

## Cấu trúc mã nguồn (Architecture)

```text
kenstudiovoicerust/
├── electron/          # Ứng dụng Desktop & Web UI (Electron + React + TypeScript + Vite)
├── backend/           # Máy chủ FastAPI, SQLite, điều phối TTS/ASR/Dubbing & Pro Studio (/pro/*)
├── omnivoice/         # Lõi mô hình TTS đa ngôn ngữ & cầu nối gọi thư viện gốc Rust
├── rust/              # 4 crate Rust PyO3 tăng tốc hiệu năng (text-rs, voice-design-rs, ssml-lite-rs, dub-qc-rs)
├── native/            # Trợ lý hệ thống gốc cho Desktop (desktop-bridge)
├── cli/               # Giao diện dòng lệnh hợp nhất
├── docs/              # Tài liệu kỹ thuật, hướng dẫn mô hình & danh mục tính năng
├── COPYRIGHT          # Chứng nhận quyền tác giả & ghi công nguồn mở
├── LICENSE            # Giấy phép GNU Affero General Public License v3.0 (AGPL-3.0-only)
└── LICENSE-NOTICE.md  # Tóm tắt phạm vi giấy phép ứng dụng & điều khoản mô hình AI
```

---

<a id="get-started"></a>

## Khởi chạy nhanh (Quick Start)

### 1. Chạy môi trường phát triển trên máy cá nhân (Desktop / Web)

Yêu cầu: **Node.js 22+**, **Bun**, **Python 3.11+** (`uv`), và **Rust / Cargo** (nếu biên dịch lại các crate trong `rust/`).

```bash
git clone https://github.com/ruanhou23/-kenstudiovoicerust.git
cd -kenstudiovoicerust

# Cài đặt phụ thuộc frontend & khởi chạy ứng dụng Electron + FastAPI backend
bun install
bun run dev
```

Chạy giao diện Web độc lập kèm backend:

```bash
bun run dev:web
```

### 2. Biên dịch lại các nhân Rust PyO3 (tùy chọn)

```bash
for crate in text-rs voice-design-rs ssml-lite-rs dub-qc-rs; do
  cargo test --manifest-path "rust/${crate}/Cargo.toml" --no-default-features
done
```

### 3. Triển khai bằng Docker (Server Mode)

Khi chạy trên máy chủ hoặc mạng LAN, truyền khóa quản trị `OMNIVOICE_API_KEY` và gắn volume `omnivoice_data` để bảo toàn dữ liệu dự án, giọng mẫu và các mô hình đã tải:

```bash
export OMNIVOICE_API_KEY="$(openssl rand -hex 32)"

docker run -d \
  --name kenstudiovoicerust \
  --gpus all \
  -p 3900:3900 \
  -v omnivoice_data:/app/omnivoice_data \
  -e OMNIVOICE_DATA_DIR=/app/omnivoice_data \
  -e OMNIVOICE_API_KEY="$OMNIVOICE_API_KEY" \
  ghcr.io/ruanhou23/kenstudiovoicerust:latest
```

### 4. Tích hợp AI Agent & MCP

- Tài liệu kết nối MCP: [docs/mcp.md](docs/mcp.md)
- Cài đặt bộ Agent skills từ kho lưu trữ: `npx skills add ruanhou23/-kenstudiovoicerust`

---

## Tài liệu tham khảo (Documentation)

- [Danh mục tính năng & Engine (Feature Catalog)](docs/feature-catalog.md)
- [Tải & quản lý mô hình cục bộ (Downloading Models)](docs/downloading-models.md)
- [Chất lượng âm thanh & Nhân bản giọng (Audio Quality)](docs/audio-quality.md)
- [Thiết kế giọng nói từ mô tả (Voice Design)](docs/electron-voice-design.md)
- [Lồng tiếng Video tự động (Video Dubbing)](docs/electron-dubbing.md)
<a id="platforms"></a>
- [Hướng dẫn Docker & Podman](docs/install/docker.md) · [Linux](docs/install/linux.md) · [Windows](docs/install/windows.md) · [macOS (Apple Silicon)](docs/install/macos.md)

---

## License & responsible use

**Copyright (C) 2026 [Ken (`ruanhou23`)](https://github.com/ruanhou23)** — Repository: [`github.com/ruanhou23/-kenstudiovoicerust`](https://github.com/ruanhou23/-kenstudiovoicerust).

Mã nguồn ứng dụng **kenstudiovoicerust** (bao gồm 4 crate tăng tốc Rust PyO3 trong `rust/` và toàn bộ tính năng Pro Studio) được phát hành theo giấy phép mã nguồn mở **[GNU Affero General Public License v3.0 (`AGPL-3.0-only`)](LICENSE)**. Chứng nhận quyền tác giả và thông tin ghi công các thành phần nền tảng (`VoiceStudio` theo `AGPL-3.0-only`, gói `omnivoice/` của Han Zhu / k2-fsa theo `Apache-2.0`) được trình bày đầy đủ trong **[COPYRIGHT](COPYRIGHT)** và **[LICENSE-NOTICE.md](LICENSE-NOTICE.md)**.

Trọng số của từng mô hình AI tải về giữ nguyên điều khoản của nhà phát hành mô hình đó (xem chi tiết tại [docs/licensing/model-inventory.md](docs/licensing/model-inventory.md)).

**Quy tắc sử dụng có trách nhiệm**: Chỉ nhân bản giọng nói khi có sự đồng ý rõ ràng của chủ sở hữu giọng nói. Nghiêm cấm sử dụng phần mềm cho mục đích mạo danh, lừa đảo hoặc vi phạm pháp luật.
