# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>
"""End-to-end unit & router tests for the 5 Pro Studio capabilities (/pro/*)."""

from __future__ import annotations

import io
import json
import math
import struct
import wave
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from api.routers import pro_studio as pro_router_module
import core.config as core_config
import core.db as core_db
from services import pro_studio


def _make_wav_bytes(
    *,
    duration_s: float = 0.25,
    sample_rate: int = 24000,
    amplitude: float = 0.35,
    freq_hz: float = 440.0,
) -> bytes:
    buf = io.BytesIO()
    nframes = max(1, int(duration_s * sample_rate))
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(nframes):
            val = int(32767 * amplitude * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)))
            val = max(-32768, min(32767, val))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


@pytest.fixture()
def studio_env(tmp_path, monkeypatch):
    db_file = tmp_path / "studio_test.db"
    out_dir = tmp_path / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(core_config, "DB_PATH", db_file)
    monkeypatch.setattr(core_db, "DB_PATH", db_file)
    monkeypatch.setattr(core_config, "OUTPUTS_DIR", out_dir)
    monkeypatch.setattr(pro_studio, "OUTPUTS_DIR", out_dir)

    with core_db.db_conn() as conn:
        conn.executescript(core_db._BASE_SCHEMA)

    app = FastAPI()
    app.include_router(pro_router_module.router)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))
    return client, out_dir, db_file


class _FakeHttpResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_remote_workers_probe_and_parallel_dispatch(studio_env, monkeypatch):
    client, out_dir, _ = studio_env

    # 1. Register two remote GPU workers
    r1 = client.post(
        "/pro/workers",
        json={
            "name": "LAN-RTX-4090",
            "base_url": "http://192.168.1.20:8000/",
            "api_token": "secret-token-1",
        },
    )
    assert r1.status_code == 200
    w1 = r1.json()
    assert w1["base_url"] == "http://192.168.1.20:8000"
    assert w1["has_token"] is True
    assert "api_token" not in w1

    r2 = client.post(
        "/pro/workers",
        json={"name": "Tailscale-A100", "base_url": "https://gpu-node.ts.net:8443"},
    )
    assert r2.status_code == 200
    w2 = r2.json()

    sample_wav = _make_wav_bytes(duration_s=0.3, sample_rate=24000, amplitude=0.4)

    def fake_urlopen(req, timeout=10.0):
        url = req.full_url
        if url.endswith("/health"):
            payload = {"gpu_name": "NVIDIA RTX 4090", "vram_gb": 24.0}
            return _FakeHttpResponse(json.dumps(payload).encode("utf-8"))
        if url.endswith("/v1/audio/speech"):
            return _FakeHttpResponse(sample_wav)
        raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(pro_studio, "urlopen", fake_urlopen)

    # 2. Probe both workers -> online
    p1 = client.post(f"/pro/workers/{w1['id']}/probe")
    assert p1.status_code == 200
    assert p1.json()["status"] == "online"
    assert p1.json()["gpu_name"] == "NVIDIA RTX 4090"
    assert p1.json()["vram_gb"] == 24.0

    p2 = client.post(f"/pro/workers/{w2['id']}/probe")
    assert p2.status_code == 200
    assert p2.json()["status"] == "online"

    # 3. Dispatch 3 lines across the 2 online workers in parallel
    disp = client.post(
        "/pro/workers/dispatch-tts",
        json={
            "lines": [
                "Welcome to episode one.",
                "Remote GPU workers render lines concurrently.",
                "Every take lands in local generation history.",
            ],
            "voice": "narrator",
            "project_name": "ep01",
        },
    )
    assert disp.status_code == 200
    body = disp.json()
    assert body["total_items"] == 3
    assert body["succeeded_items"] == 3
    assert body["failed_items"] == 0
    used_workers = {item["worker_name"] for item in body["results"]}
    assert used_workers == {"LAN-RTX-4090", "Tailscale-A100"}
    for item in body["results"]:
        assert (out_dir / item["audio_filename"]).is_file()

    ov = client.get("/pro/overview").json()
    assert ov["workers_total"] == 2
    assert ov["workers_online"] == 2
    assert len(ov["recent_generations"]) == 3


def test_batch_rules_preview_sanitization_and_report_exports(studio_env):
    client, out_dir, _ = studio_env

    # Prevent path traversal in custom templates
    prev = client.post(
        "/pro/batch-rules/preview-names",
        json={
            "naming_template": "../../outside/{project}_{index:03d}_{voice}.wav",
            "project_name": "podcast_s1",
            "count": 2,
            "voice": "host",
        },
    )
    assert prev.status_code == 200
    names = prev.json()["filenames"]
    assert names == ["podcast_s1_001_host.wav", "podcast_s1_002_host.wav"]

    rule_res = client.post(
        "/pro/batch-rules",
        json={
            "name": "Podcast Master Rule",
            "project_name": "podcast_s1",
            "output_subdir": "season1",
            "naming_template": "{project}_{index:03d}_{voice}.wav",
            "default_voice": "host",
            "default_language": "vi",
            "commercial_only": True,
        },
    )
    assert rule_res.status_code == 200
    rule = rule_res.json()

    # Seed one generation row + real WAV
    wav_path = out_dir / "seed0001.wav"
    wav_path.write_bytes(_make_wav_bytes(duration_s=0.4))
    with core_db.db_conn() as conn:
        conn.execute(
            "INSERT INTO generation_history (id, text, mode, language, audio_path, duration_seconds, generation_time, created_at) "
            "VALUES ('seed0001', 'Xin chao studio', 'custom', 'vi', 'seed0001.wav', 0.4, 0.12, 1700000000)"
        )

    rep_res = client.post(
        "/pro/batch-reports/generate",
        json={
            "title": "Season 1 Batch",
            "project_name": "podcast_s1",
            "rule_id": rule["id"],
        },
    )
    assert rep_res.status_code == 200
    rep_id = rep_res.json()["id"]

    for fmt, expected_token in [
        ("csv", "podcast_s1_001_default.wav"),
        ("md", "# Season 1 Batch"),
        ("json", '"project_name": "podcast_s1"'),
    ]:
        exp = client.get(f"/pro/batch-reports/{rep_id}/export?fmt={fmt}")
        assert exp.status_code == 200
        assert expected_token in exp.text


def test_revisions_ab_compare_preflight_and_delivery_zip(studio_env):
    client, out_dir, _ = studio_env

    # Create two WAV files (v1 clean, v2 slightly longer with updated line)
    (out_dir / "take_v1.wav").write_bytes(_make_wav_bytes(duration_s=0.25, amplitude=0.35))
    (out_dir / "take_v2.wav").write_bytes(_make_wav_bytes(duration_s=0.45, amplitude=0.40))

    rev1 = client.post(
        "/pro/revisions",
        json={
            "project_name": "trailer",
            "item_key": "hero_line",
            "audio_filename": "take_v1.wav",
            "text": "Dawn breaks over the mountain.",
            "voice_id": "cinema",
            "model_id": "hexgrad/Kokoro-82M",
            "notes": "First pass",
            "approved": False,
        },
    ).json()
    assert rev1["version_num"] == 1

    rev2 = client.post(
        "/pro/revisions",
        json={
            "project_name": "trailer",
            "item_key": "hero_line",
            "audio_filename": "take_v2.wav",
            "text": "Dawn breaks over the silent mountain.",
            "voice_id": "cinema",
            "model_id": "hexgrad/Kokoro-82M",
            "notes": "Director approved timing",
            "approved": True,
        },
    ).json()
    assert rev2["version_num"] == 2
    assert rev2["approved"] is True

    # A/B comparison (uses Rust-backed word_error_rate)
    cmp_res = client.get(
        f"/pro/revisions/compare?left_id={rev1['id']}&right_id={rev2['id']}"
    )
    assert cmp_res.status_code == 200
    cmp_body = cmp_res.json()
    assert cmp_body["identical_audio"] is False
    assert cmp_body["text_drift_wer"] > 0.0
    assert cmp_body["duration_delta_seconds"] == pytest.approx(0.2, abs=0.02)
    assert cmp_body["sample_rate_match"] is True

    # Restore v1 into generation_history
    restored = client.post(f"/pro/revisions/{rev1['id']}/restore")
    assert restored.status_code == 200
    assert (out_dir / restored.json()["audio_filename"]).is_file()

    # Preflight QC on approved trailer revisions -> 100% ready
    pf_ok = client.post(
        "/pro/preflight",
        json={
            "project_name": "trailer",
            "naming_template": "{project}_{index:03d}_{voice}.wav",
            "approved_only": True,
            "commercial_delivery": True,
        },
    )
    assert pf_ok.status_code == 200
    assert pf_ok.json()["ready"] is True
    assert pf_ok.json()["score"] == 100

    # Preflight catches non-commercial CC-BY-NC model tag when commercial_delivery=True
    (out_dir / "nc_take.wav").write_bytes(_make_wav_bytes(duration_s=0.2, amplitude=1.0))
    nc_rev = client.post(
        "/pro/revisions",
        json={
            "project_name": "nc_proj",
            "item_key": "line_nc",
            "audio_filename": "nc_take.wav",
            "text": "Non-commercial weight test",
            "model_id": "SWivid/F5-TTS",
            "approved": True,
        },
    )
    assert nc_rev.status_code == 200
    # Use a model explicitly listed as CC-BY-NC in backend/config/model_licenses.json
    (out_dir / "nc_take2.wav").write_bytes(_make_wav_bytes(duration_s=0.2, amplitude=1.0))
    restricted_models = pro_studio._load_non_commercial_models()
    if restricted_models:
        sample_nc_model = next(iter(restricted_models.keys()))
        client.post(
            "/pro/revisions",
            json={
                "project_name": "nc_flagged",
                "item_key": "line_01",
                "audio_filename": "nc_take2.wav",
                "text": "Restricted test",
                "model_id": sample_nc_model,
                "approved": True,
            },
        )
        pf_nc = client.post(
            "/pro/preflight",
            json={
                "project_name": "nc_flagged",
                "commercial_delivery": True,
            },
        ).json()
        assert pf_nc["ready"] is False
        lic_check = next(c for c in pf_nc["checks"] if c["id"] == "commercial_licence")
        assert lic_check["status"] == "fail"

    # Build complete ZIP delivery package for approved trailer
    dl_res = client.post(
        "/pro/deliveries",
        json={
            "name": "Trailer Final Handoff",
            "project_name": "trailer",
            "naming_template": "{project}_{index:03d}_{voice}.wav",
            "notes": "Mastered at 24kHz mono.",
            "approved_only": True,
            "include_captions": True,
        },
    )
    assert dl_res.status_code == 200
    delivery = dl_res.json()
    assert delivery["item_count"] == 1

    zip_resp = client.get(f"/pro/deliveries/{delivery['id']}/download")
    assert zip_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_resp.content), "r") as zf:
        names = set(zf.namelist())
        assert "audio/trailer_001_cinema.wav" in names
        assert "captions/captions.srt" in names
        assert "captions/captions.vtt" in names
        assert "MANIFEST.json" in names
        assert "DELIVERY_NOTES.md" in names
        manifest = json.loads(zf.read("MANIFEST.json").decode("utf-8"))
        assert manifest["item_count"] == 1
        assert manifest["items"][0]["sha256"] == rev2["sha256"]
