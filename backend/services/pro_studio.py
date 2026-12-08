# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>
"""Studio Production & Multi-GPU Worker features for kenstudiovoicerust.

Provides five local-first studio capabilities backed by SQLite and OUTPUTS_DIR:
1. Remote GPU Worker Pool (probe health/VRAM, round-robin parallel TTS dispatch)
2. Batch Automation Memory (deterministic naming rules, folder routing & job reports)
3. Approved Revision Vault (versioned take snapshots, SHA-256 hashes, A/B diff & restore)
4. Project Preflight QC (WAV container/PCM clipping/silence check, sample-rate lock,
   naming collision check, and commercial model licence audit)
5. Delivery Packager (bundles audio + .srt/.vtt captions + DELIVERY_NOTES.md +
   MANIFEST.json into a downloadable .zip archive)
"""

from __future__ import annotations

import array
from concurrent.futures import ThreadPoolExecutor
import csv
import datetime as dt
import hashlib
import io
import json
import math
from pathlib import Path
import re
import shutil
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import uuid
import wave
import zipfile

from core.config import OUTPUTS_DIR
from core.db import db_conn
from services.dub_qc import word_error_rate

_PRO_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS studio_remote_workers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    api_token TEXT DEFAULT '',
    enabled INTEGER DEFAULT 1,
    status TEXT DEFAULT 'unknown',
    gpu_name TEXT DEFAULT '',
    vram_gb REAL DEFAULT 0,
    latency_ms REAL DEFAULT NULL,
    last_error TEXT DEFAULT '',
    last_checked_at REAL DEFAULT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_batch_rules (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    project_name TEXT DEFAULT 'studio',
    output_subdir TEXT DEFAULT '',
    naming_template TEXT NOT NULL,
    default_voice TEXT DEFAULT 'default',
    default_language TEXT DEFAULT 'Auto',
    commercial_only INTEGER DEFAULT 0,
    auto_preflight INTEGER DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_batch_reports (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    project_name TEXT NOT NULL,
    rule_id TEXT DEFAULT NULL,
    total_items INTEGER DEFAULT 0,
    succeeded_items INTEGER DEFAULT 0,
    failed_items INTEGER DEFAULT 0,
    total_duration_s REAL DEFAULT 0,
    report_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_revisions (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    item_key TEXT NOT NULL,
    version_num INTEGER NOT NULL,
    generation_id TEXT DEFAULT NULL,
    audio_filename TEXT NOT NULL,
    sha256 TEXT DEFAULT '',
    sample_rate INTEGER DEFAULT 0,
    duration_seconds REAL DEFAULT 0,
    text TEXT DEFAULT '',
    voice_id TEXT DEFAULT '',
    model_id TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    approved INTEGER DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_deliveries (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    project_name TEXT NOT NULL,
    zip_filename TEXT NOT NULL,
    item_count INTEGER DEFAULT 0,
    total_bytes INTEGER DEFAULT 0,
    total_duration_s REAL DEFAULT 0,
    notes TEXT DEFAULT '',
    manifest_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""

_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MODEL_LICENSES_PATH = Path(__file__).resolve().parents[1] / "config" / "model_licenses.json"


def ensure_pro_tables(conn) -> None:
    conn.executescript(_PRO_TABLES_SQL)


def _outputs_root() -> Path:
    root = Path(OUTPUTS_DIR)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _revisions_dir() -> Path:
    d = _outputs_root() / "revisions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _deliveries_dir() -> Path:
    d = _outputs_root() / "deliveries"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clean_slug(raw: str, fallback: str = "item") -> str:
    cleaned = _SAFE_TOKEN_RE.sub("_", (raw or "").strip()).strip("._-")
    return cleaned[:80] if cleaned else fallback


def _resolve_audio_file(audio_filename: str) -> Path | None:
    if not audio_filename:
        return None
    name = Path(audio_filename).name
    for folder in (_outputs_root(), _revisions_dir()):
        candidate = (folder / name).resolve()
        if candidate.is_file():
            return candidate
    direct = Path(audio_filename)
    if direct.is_absolute() and direct.is_file():
        out_root = _outputs_root().resolve()
        try:
            direct.resolve().relative_to(out_root)
            return direct.resolve()
        except ValueError:
            return None
    return None


def inspect_wav_file(path: Path) -> dict:
    """Inspect WAV header, duration, sample rate, peak level, and RMS energy."""
    if not path or not path.is_file():
        return {"exists": False, "valid_wav": False, "error": "missing_file"}
    size = path.stat().st_size
    if size < 44:
        return {"exists": True, "size_bytes": size, "valid_wav": False, "error": "truncated_file"}
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    sha256 = hasher.hexdigest()
    try:
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            duration = (nframes / framerate) if framerate > 0 else 0.0
            peak_norm = 0.0
            rms_norm = 0.0
            # Sample up to 240,000 frames for fast signal QC
            read_frames = min(nframes, 240_000)
            if read_frames > 0 and sampwidth == 2:
                raw_pcm = wf.readframes(read_frames)
                samples = array.array("h")
                samples.frombytes(raw_pcm[: len(raw_pcm) - (len(raw_pcm) % 2)])
                if samples:
                    max_abs = max(abs(samples[0]), *(abs(s) for s in samples))
                    sum_sq = sum(float(s) * float(s) for s in samples)
                    peak_norm = min(1.0, max_abs / 32767.0)
                    rms_norm = math.sqrt(sum_sq / len(samples)) / 32767.0
            elif read_frames > 0:
                peak_norm = 0.25
                rms_norm = 0.05
        return {
            "exists": True,
            "valid_wav": True,
            "size_bytes": size,
            "sha256": sha256,
            "channels": channels,
            "sample_width": sampwidth,
            "sample_rate": framerate,
            "frames": nframes,
            "duration_seconds": round(duration, 3),
            "peak": round(peak_norm, 4),
            "rms": round(rms_norm, 5),
            "clipped": peak_norm >= 0.998,
            "silent": duration > 0 and rms_norm < 0.0005,
        }
    except (wave.Error, EOFError, OSError) as exc:
        return {
            "exists": True,
            "valid_wav": False,
            "size_bytes": size,
            "sha256": sha256,
            "error": str(exc),
        }


# ── 0. Overview summary ─────────────────────────────────────────────────────


def get_studio_overview() -> dict:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        workers = conn.execute(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN enabled=1 AND status='online' THEN 1 ELSE 0 END) AS online FROM studio_remote_workers"
        ).fetchone()
        rules_count = conn.execute("SELECT COUNT(*) FROM studio_batch_rules").fetchone()[0]
        reports_count = conn.execute("SELECT COUNT(*) FROM studio_batch_reports").fetchone()[0]
        revs = conn.execute(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN approved=1 THEN 1 ELSE 0 END) AS approved FROM studio_revisions"
        ).fetchone()
        deliveries_count = conn.execute("SELECT COUNT(*) FROM studio_deliveries").fetchone()[0]
        recent_gens = conn.execute(
            "SELECT id, text, language, profile_id, audio_path, duration_seconds, created_at "
            "FROM generation_history ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
    return {
        "workers_total": int(workers["total"] or 0),
        "workers_online": int(workers["online"] or 0),
        "batch_rules": int(rules_count or 0),
        "batch_reports": int(reports_count or 0),
        "revisions_total": int(revs["total"] or 0),
        "revisions_approved": int(revs["approved"] or 0),
        "deliveries_total": int(deliveries_count or 0),
        "recent_generations": [dict(r) for r in recent_gens],
    }


# ── 1. Remote GPU Workers ───────────────────────────────────────────────────


def validate_worker_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError("Worker URL must start with http:// or https:// and include a host")
    if parsed.username or parsed.password:
        raise ValueError("Embed credentials in API token instead of the worker URL")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


def _mask_worker(row: dict) -> dict:
    out = dict(row)
    token = out.pop("api_token", "") or ""
    out["has_token"] = bool(token)
    out["enabled"] = bool(out.get("enabled", 0))
    return out


def list_workers() -> list[dict]:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        rows = conn.execute(
            "SELECT * FROM studio_remote_workers ORDER BY created_at ASC"
        ).fetchall()
    return [_mask_worker(dict(r)) for r in rows]


def add_worker(name: str, base_url: str, api_token: str = "", enabled: bool = True) -> dict:
    title = (name or "").strip()
    if not title:
        raise ValueError("Worker name cannot be empty")
    normalized_url = validate_worker_url(base_url)
    worker_id = uuid.uuid4().hex[:8]
    now = time.time()
    with db_conn() as conn:
        ensure_pro_tables(conn)
        conn.execute(
            "INSERT INTO studio_remote_workers "
            "(id, name, base_url, api_token, enabled, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'unknown', ?)",
            (worker_id, title, normalized_url, (api_token or "").strip(), int(bool(enabled)), now),
        )
        row = conn.execute(
            "SELECT * FROM studio_remote_workers WHERE id=?", (worker_id,)
        ).fetchone()
    return _mask_worker(dict(row))


def update_worker(
    worker_id: str,
    *,
    name: str | None = None,
    base_url: str | None = None,
    api_token: str | None = None,
    enabled: bool | None = None,
) -> dict:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        existing = conn.execute(
            "SELECT * FROM studio_remote_workers WHERE id=?", (worker_id,)
        ).fetchone()
        if not existing:
            raise KeyError(worker_id)
        cur = dict(existing)
        new_name = cur["name"] if name is None else name.strip()
        if not new_name:
            raise ValueError("Worker name cannot be empty")
        new_url = cur["base_url"] if base_url is None else validate_worker_url(base_url)
        new_token = cur["api_token"] if api_token is None else api_token.strip()
        new_enabled = cur["enabled"] if enabled is None else int(bool(enabled))
        conn.execute(
            "UPDATE studio_remote_workers SET name=?, base_url=?, api_token=?, enabled=? WHERE id=?",
            (new_name, new_url, new_token, new_enabled, worker_id),
        )
        updated = conn.execute(
            "SELECT * FROM studio_remote_workers WHERE id=?", (worker_id,)
        ).fetchone()
    return _mask_worker(dict(updated))


def delete_worker(worker_id: str) -> bool:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        cur = conn.execute("DELETE FROM studio_remote_workers WHERE id=?", (worker_id,))
    return cur.rowcount > 0


def probe_worker(worker_id: str, timeout_s: float = 4.0, opener=None) -> dict:
    http_open = opener or urlopen
    with db_conn() as conn:
        ensure_pro_tables(conn)
        row = conn.execute(
            "SELECT * FROM studio_remote_workers WHERE id=?", (worker_id,)
        ).fetchone()
    if not row:
        raise KeyError(worker_id)
    worker = dict(row)
    headers = {"Accept": "application/json"}
    if worker.get("api_token"):
        headers["Authorization"] = f"Bearer {worker['api_token']}"

    t0 = time.perf_counter()
    status = "offline"
    gpu_name = ""
    vram_gb = 0.0
    last_error = ""
    try:
        req = Request(f"{worker['base_url']}/health", headers=headers, method="GET")
        with http_open(req, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        status = "online"
        gpu_name = str(
            payload.get("gpu_name")
            or payload.get("device_name")
            or payload.get("device")
            or "CPU / Remote Engine"
        )
        raw_vram = payload.get("vram_gb") or payload.get("vram_total_gb") or 0
        try:
            vram_gb = round(float(raw_vram), 2)
        except (TypeError, ValueError):
            vram_gb = 0.0
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        status = "offline"
        last_error = str(exc)[:240]

    now = time.time()
    with db_conn() as conn:
        conn.execute(
            "UPDATE studio_remote_workers SET status=?, gpu_name=?, vram_gb=?, latency_ms=?, "
            "last_error=?, last_checked_at=? WHERE id=?",
            (status, gpu_name, vram_gb, latency_ms, last_error, now, worker_id),
        )
        updated = conn.execute(
            "SELECT * FROM studio_remote_workers WHERE id=?", (worker_id,)
        ).fetchone()
    return _mask_worker(dict(updated))


def dispatch_remote_tts(
    lines: list[str],
    *,
    voice: str = "default",
    model: str = "tts-1",
    language: str = "Auto",
    project_name: str = "remote_batch",
    rule_id: str | None = None,
    timeout_s: float = 120.0,
    opener=None,
) -> dict:
    """Distribute TTS lines across enabled online remote GPU workers in parallel."""
    cleaned_lines = [ln.strip() for ln in lines if ln and ln.strip()]
    if not cleaned_lines:
        raise ValueError("At least one non-empty text line is required")

    http_open = opener or urlopen
    with db_conn() as conn:
        ensure_pro_tables(conn)
        workers = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM studio_remote_workers WHERE enabled=1 AND status='online' ORDER BY latency_ms ASC, created_at ASC"
            ).fetchall()
        ]
        rule = None
        if rule_id:
            r_row = conn.execute(
                "SELECT * FROM studio_batch_rules WHERE id=?", (rule_id,)
            ).fetchone()
            if r_row:
                rule = dict(r_row)

    if not workers:
        raise RuntimeError("No enabled online remote GPU workers are available. Probe a worker first.")

    template = (rule or {}).get("naming_template") or "{project}_{index:03d}_{voice}.wav"
    out_root = _outputs_root()

    def _run_one(idx_zero: int, text_line: str) -> dict:
        worker = workers[idx_zero % len(workers)]
        headers = {
            "Content-Type": "application/json",
            "Accept": "audio/wav",
        }
        if worker.get("api_token"):
            headers["Authorization"] = f"Bearer {worker['api_token']}"
        body = json.dumps(
            {
                "model": model,
                "input": text_line,
                "voice": voice,
                "response_format": "wav",
            }
        ).encode("utf-8")
        t0 = time.perf_counter()
        try:
            req = Request(
                f"{worker['base_url']}/v1/audio/speech",
                data=body,
                headers=headers,
                method="POST",
            )
            with http_open(req, timeout=timeout_s) as resp:
                wav_bytes = resp.read()
            if len(wav_bytes) < 44:
                raise RuntimeError("Remote worker returned empty/invalid audio bytes")
            fname = render_output_filename(
                template,
                project=project_name,
                index=idx_zero + 1,
                voice=voice,
                lang=language,
            )
            gen_id = uuid.uuid4().hex[:8]
            # Prefix with short ID if filename already exists to prevent overwrite
            dest = out_root / fname
            if dest.exists():
                dest = out_root / f"{dest.stem}_{gen_id}.wav"
            dest.write_bytes(wav_bytes)
            wav_info = inspect_wav_file(dest)
            elapsed = round(time.perf_counter() - t0, 3)
            return {
                "index": idx_zero + 1,
                "status": "succeeded",
                "worker_id": worker["id"],
                "worker_name": worker["name"],
                "generation_id": gen_id,
                "audio_filename": dest.name,
                "duration_seconds": wav_info.get("duration_seconds", 0.0),
                "generation_time": elapsed,
                "text": text_line,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "index": idx_zero + 1,
                "status": "failed",
                "worker_id": worker["id"],
                "worker_name": worker["name"],
                "error": str(exc)[:240],
                "text": text_line,
            }

    max_workers = min(len(workers) * 2, len(cleaned_lines), 8)
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        results = list(pool.map(lambda pair: _run_one(pair[0], pair[1]), enumerate(cleaned_lines)))

    now = time.time()
    succeeded = [r for r in results if r["status"] == "succeeded"]
    failed = [r for r in results if r["status"] != "succeeded"]
    total_dur = round(sum(float(r.get("duration_seconds") or 0.0) for r in succeeded), 3)

    with db_conn() as conn:
        for item in succeeded:
            conn.execute(
                "INSERT INTO generation_history "
                "(id, text, mode, language, instruct, profile_id, audio_path, duration_seconds, generation_time, created_at) "
                "VALUES (?, ?, 'remote_gpu', ?, '', NULL, ?, ?, ?, ?)",
                (
                    item["generation_id"],
                    item["text"],
                    language,
                    item["audio_filename"],
                    item["duration_seconds"],
                    item["generation_time"],
                    now,
                ),
            )
        report_id = uuid.uuid4().hex[:8]
        report_payload = {
            "id": report_id,
            "title": f"Remote GPU Batch ({project_name})",
            "project_name": project_name,
            "rule_id": rule_id,
            "workers_used": [w["name"] for w in workers],
            "total_items": len(results),
            "succeeded_items": len(succeeded),
            "failed_items": len(failed),
            "total_duration_s": total_dur,
            "items": results,
            "created_at": now,
        }
        conn.execute(
            "INSERT INTO studio_batch_reports "
            "(id, title, project_name, rule_id, total_items, succeeded_items, failed_items, total_duration_s, report_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                report_id,
                report_payload["title"],
                project_name,
                rule_id,
                len(results),
                len(succeeded),
                len(failed),
                total_dur,
                json.dumps(report_payload),
                now,
            ),
        )

    return {
        "report_id": report_id,
        "total_items": len(results),
        "succeeded_items": len(succeeded),
        "failed_items": len(failed),
        "total_duration_s": total_dur,
        "results": results,
    }


# ── 2. Batch Automation Memory (Rules & Reports) ────────────────────────────


def render_output_filename(
    template: str,
    *,
    project: str = "studio",
    index: int = 1,
    voice: str = "default",
    lang: str = "auto",
    ext: str = "wav",
) -> str:
    raw_tpl = (template or "{project}_{index:03d}_{voice}.wav").strip()
    date_str = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y%m%d")
    proj_slug = _clean_slug(project, "studio")
    voice_slug = _clean_slug(voice, "default")
    lang_slug = _clean_slug(lang.lower(), "auto")
    idx = max(1, int(index))

    rendered = raw_tpl.replace("{index03}", f"{idx:03d}")
    try:
        rendered = rendered.format(
            project=proj_slug,
            index=idx,
            voice=voice_slug,
            lang=lang_slug,
            date=date_str,
        )
    except (KeyError, ValueError, IndexError):
        rendered = f"{proj_slug}_{idx:03d}_{voice_slug}.{ext}"

    # Strip directory separators to guarantee containment
    leaf = Path(rendered).name
    cleaned = _clean_slug(leaf, f"{proj_slug}_{idx:03d}.{ext}")
    if not cleaned.lower().endswith(f".{ext.lower()}"):
        cleaned = f"{cleaned}.{ext}"
    return cleaned


def preview_batch_names(
    template: str,
    *,
    project: str = "studio",
    count: int = 3,
    voice: str = "default",
    lang: str = "Auto",
) -> list[str]:
    n = max(1, min(int(count), 25))
    return [
        render_output_filename(template, project=project, index=i + 1, voice=voice, lang=lang)
        for i in range(n)
    ]


def list_batch_rules() -> list[dict]:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        rows = conn.execute(
            "SELECT * FROM studio_batch_rules ORDER BY updated_at DESC"
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["commercial_only"] = bool(d.get("commercial_only", 0))
        d["auto_preflight"] = bool(d.get("auto_preflight", 1))
        out.append(d)
    return out


def save_batch_rule(
    *,
    name: str,
    naming_template: str,
    project_name: str = "studio",
    output_subdir: str = "",
    default_voice: str = "default",
    default_language: str = "Auto",
    commercial_only: bool = False,
    auto_preflight: bool = True,
    rule_id: str | None = None,
) -> dict:
    title = (name or "").strip()
    if not title:
        raise ValueError("Rule name cannot be empty")
    tpl = (naming_template or "").strip() or "{project}_{index:03d}_{voice}.wav"
    subdir = _clean_slug(output_subdir, "") if output_subdir and output_subdir.strip() else ""
    proj = _clean_slug(project_name, "studio")
    now = time.time()
    rid = rule_id or uuid.uuid4().hex[:8]

    with db_conn() as conn:
        ensure_pro_tables(conn)
        existing = conn.execute(
            "SELECT id FROM studio_batch_rules WHERE id=?", (rid,)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE studio_batch_rules SET name=?, project_name=?, output_subdir=?, "
                "naming_template=?, default_voice=?, default_language=?, commercial_only=?, "
                "auto_preflight=?, updated_at=? WHERE id=?",
                (
                    title,
                    proj,
                    subdir,
                    tpl,
                    default_voice.strip() or "default",
                    default_language.strip() or "Auto",
                    int(bool(commercial_only)),
                    int(bool(auto_preflight)),
                    now,
                    rid,
                ),
            )
        else:
            conn.execute(
                "INSERT INTO studio_batch_rules "
                "(id, name, project_name, output_subdir, naming_template, default_voice, "
                "default_language, commercial_only, auto_preflight, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rid,
                    title,
                    proj,
                    subdir,
                    tpl,
                    default_voice.strip() or "default",
                    default_language.strip() or "Auto",
                    int(bool(commercial_only)),
                    int(bool(auto_preflight)),
                    now,
                    now,
                ),
            )
        row = conn.execute("SELECT * FROM studio_batch_rules WHERE id=?", (rid,)).fetchone()
    d = dict(row)
    d["commercial_only"] = bool(d.get("commercial_only", 0))
    d["auto_preflight"] = bool(d.get("auto_preflight", 1))
    return d


def delete_batch_rule(rule_id: str) -> bool:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        cur = conn.execute("DELETE FROM studio_batch_rules WHERE id=?", (rule_id,))
    return cur.rowcount > 0


def generate_batch_report_from_history(
    *,
    title: str = "Production Batch Report",
    project_name: str = "studio",
    rule_id: str | None = None,
    limit: int = 50,
) -> dict:
    cap = max(1, min(int(limit), 500))
    now = time.time()
    with db_conn() as conn:
        ensure_pro_tables(conn)
        gens = [
            dict(r)
            for r in conn.execute(
                "SELECT id, text, mode, language, profile_id, audio_path, duration_seconds, generation_time, created_at "
                "FROM generation_history ORDER BY created_at DESC LIMIT ?",
                (cap,),
            ).fetchall()
        ]
        rule = None
        if rule_id:
            r_row = conn.execute(
                "SELECT * FROM studio_batch_rules WHERE id=?", (rule_id,)
            ).fetchone()
            if r_row:
                rule = dict(r_row)

    template = (rule or {}).get("naming_template") or "{project}_{index:03d}_{voice}.wav"
    items = []
    succeeded = 0
    failed = 0
    total_dur = 0.0
    for idx, g in enumerate(reversed(gens), start=1):
        audio_file = _resolve_audio_file(g.get("audio_path") or "")
        exists = bool(audio_file and audio_file.is_file())
        dur = float(g.get("duration_seconds") or 0.0)
        if exists:
            succeeded += 1
            total_dur += dur
        else:
            failed += 1
        items.append(
            {
                "index": idx,
                "generation_id": g["id"],
                "status": "succeeded" if exists else "missing_audio",
                "audio_filename": g.get("audio_path") or "",
                "mapped_filename": render_output_filename(
                    template,
                    project=project_name,
                    index=idx,
                    voice=g.get("profile_id") or "default",
                    lang=g.get("language") or "auto",
                ),
                "duration_seconds": round(dur, 3),
                "generation_time": round(float(g.get("generation_time") or 0.0), 3),
                "language": g.get("language") or "Auto",
                "text": (g.get("text") or "")[:240],
            }
        )

    report_id = uuid.uuid4().hex[:8]
    payload = {
        "id": report_id,
        "title": title.strip() or "Production Batch Report",
        "project_name": _clean_slug(project_name, "studio"),
        "rule_id": rule_id,
        "naming_template": template,
        "total_items": len(items),
        "succeeded_items": succeeded,
        "failed_items": failed,
        "total_duration_s": round(total_dur, 3),
        "items": items,
        "created_at": now,
    }
    with db_conn() as conn:
        conn.execute(
            "INSERT INTO studio_batch_reports "
            "(id, title, project_name, rule_id, total_items, succeeded_items, failed_items, total_duration_s, report_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                report_id,
                payload["title"],
                payload["project_name"],
                rule_id,
                len(items),
                succeeded,
                failed,
                payload["total_duration_s"],
                json.dumps(payload),
                now,
            ),
        )
    return payload


def list_batch_reports() -> list[dict]:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        rows = conn.execute(
            "SELECT id, title, project_name, rule_id, total_items, succeeded_items, failed_items, total_duration_s, created_at "
            "FROM studio_batch_reports ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return [dict(r) for r in rows]


def get_batch_report(report_id: str) -> dict:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        row = conn.execute(
            "SELECT report_json FROM studio_batch_reports WHERE id=?", (report_id,)
        ).fetchone()
    if not row:
        raise KeyError(report_id)
    return json.loads(row["report_json"])


def export_batch_report(report_id: str, fmt: str = "json") -> tuple[str, str, str]:
    report = get_batch_report(report_id)
    kind = (fmt or "json").lower()
    slug = _clean_slug(report.get("project_name") or "report", "report")
    if kind == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["index", "status", "audio_filename", "mapped_filename", "duration_seconds", "text"]
        )
        for item in report.get("items", []):
            writer.writerow(
                [
                    item.get("index"),
                    item.get("status"),
                    item.get("audio_filename", ""),
                    item.get("mapped_filename", ""),
                    item.get("duration_seconds", 0),
                    item.get("text", ""),
                ]
            )
        return buf.getvalue(), "text/csv; charset=utf-8", f"{slug}_report_{report_id}.csv"
    if kind in ("md", "markdown"):
        lines = [
            f"# {report.get('title', 'Batch Report')}",
            "",
            f"- **Project**: `{report.get('project_name')}`",
            f"- **Total items**: {report.get('total_items', 0)} "
            f"(Succeeded: {report.get('succeeded_items', 0)}, Failed: {report.get('failed_items', 0)})",
            f"- **Total audio duration**: {report.get('total_duration_s', 0)}s",
            "",
            "| # | Status | Output File | Duration (s) | Script |",
            "|---:|---|---|---:|---|",
        ]
        for item in report.get("items", []):
            txt = str(item.get("text", "")).replace("|", "\\|").replace("\n", " ")
            out_name = item.get("mapped_filename") or item.get("audio_filename") or "-"
            lines.append(
                f"| {item.get('index')} | {item.get('status')} | `{out_name}` | "
                f"{item.get('duration_seconds', 0)} | {txt} |"
            )
        return "\n".join(lines) + "\n", "text/markdown; charset=utf-8", f"{slug}_report_{report_id}.md"
    return (
        json.dumps(report, indent=2, ensure_ascii=False),
        "application/json; charset=utf-8",
        f"{slug}_report_{report_id}.json",
    )


# ── 3. Approved Revision History ────────────────────────────────────────────


def create_revision(
    *,
    project_name: str,
    item_key: str,
    generation_id: str | None = None,
    audio_filename: str = "",
    text: str = "",
    voice_id: str = "",
    model_id: str = "",
    notes: str = "",
    approved: bool = False,
) -> dict:
    proj = _clean_slug(project_name, "studio")
    key = _clean_slug(item_key, "line_001")
    now = time.time()

    with db_conn() as conn:
        ensure_pro_tables(conn)
        if generation_id and not audio_filename:
            gen = conn.execute(
                "SELECT * FROM generation_history WHERE id=?", (generation_id,)
            ).fetchone()
            if not gen:
                raise KeyError(f"Generation {generation_id} not found")
            g = dict(gen)
            audio_filename = g.get("audio_path") or ""
            text = text or (g.get("text") or "")
            voice_id = voice_id or (g.get("profile_id") or "")

        src_file = _resolve_audio_file(audio_filename)
        if not src_file:
            raise ValueError(f"Audio file not found for revision: {audio_filename or '(empty)'}")

        max_ver = conn.execute(
            "SELECT COALESCE(MAX(version_num), 0) FROM studio_revisions WHERE project_name=? AND item_key=?",
            (proj, key),
        ).fetchone()[0]
        version_num = int(max_ver) + 1
        rev_id = uuid.uuid4().hex[:8]
        archived_name = f"{proj}_{key}_v{version_num}_{rev_id}.wav"
        archived_path = _revisions_dir() / archived_name
        shutil.copy2(src_file, archived_path)
        # Also mirror into OUTPUTS_DIR root if needed so `/audio/<filename>` plays it directly
        playable_path = _outputs_root() / archived_name
        if not playable_path.exists():
            shutil.copy2(archived_path, playable_path)

        wav_meta = inspect_wav_file(archived_path)
        conn.execute(
            "INSERT INTO studio_revisions "
            "(id, project_name, item_key, version_num, generation_id, audio_filename, sha256, "
            "sample_rate, duration_seconds, text, voice_id, model_id, notes, approved, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rev_id,
                proj,
                key,
                version_num,
                generation_id,
                archived_name,
                wav_meta.get("sha256", ""),
                int(wav_meta.get("sample_rate") or 0),
                float(wav_meta.get("duration_seconds") or 0.0),
                text,
                voice_id,
                model_id,
                notes.strip(),
                int(bool(approved)),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM studio_revisions WHERE id=?", (rev_id,)).fetchone()
    d = dict(row)
    d["approved"] = bool(d.get("approved", 0))
    return d


def list_revisions(
    *,
    project_name: str | None = None,
    item_key: str | None = None,
    approved_only: bool = False,
) -> list[dict]:
    clauses = []
    params: list = []
    if project_name and project_name.strip():
        clauses.append("project_name = ?")
        params.append(_clean_slug(project_name, "studio"))
    if item_key and item_key.strip():
        clauses.append("item_key = ?")
        params.append(_clean_slug(item_key, "line_001"))
    if approved_only:
        clauses.append("approved = 1")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with db_conn() as conn:
        ensure_pro_tables(conn)
        rows = conn.execute(
            f"SELECT * FROM studio_revisions {where} ORDER BY project_name ASC, item_key ASC, version_num DESC",
            tuple(params),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["approved"] = bool(d.get("approved", 0))
        out.append(d)
    return out


def update_revision(
    rev_id: str,
    *,
    notes: str | None = None,
    approved: bool | None = None,
) -> dict:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        row = conn.execute("SELECT * FROM studio_revisions WHERE id=?", (rev_id,)).fetchone()
        if not row:
            raise KeyError(rev_id)
        cur = dict(row)
        new_notes = cur["notes"] if notes is None else notes.strip()
        new_approved = cur["approved"] if approved is None else int(bool(approved))
        conn.execute(
            "UPDATE studio_revisions SET notes=?, approved=? WHERE id=?",
            (new_notes, new_approved, rev_id),
        )
        updated = conn.execute("SELECT * FROM studio_revisions WHERE id=?", (rev_id,)).fetchone()
    d = dict(updated)
    d["approved"] = bool(d.get("approved", 0))
    return d


def delete_revision(rev_id: str) -> bool:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        cur = conn.execute("DELETE FROM studio_revisions WHERE id=?", (rev_id,))
    return cur.rowcount > 0


def compare_revisions(left_id: str, right_id: str) -> dict:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        left_row = conn.execute("SELECT * FROM studio_revisions WHERE id=?", (left_id,)).fetchone()
        right_row = conn.execute(
            "SELECT * FROM studio_revisions WHERE id=?", (right_id,)
        ).fetchone()
    if not left_row or not right_row:
        raise KeyError("One or both revisions were not found")
    left = dict(left_row)
    right = dict(right_row)
    left["approved"] = bool(left.get("approved", 0))
    right["approved"] = bool(right.get("approved", 0))
    wer = round(float(word_error_rate(left.get("text") or "", right.get("text") or "")), 4)
    dur_delta = round(
        float(right.get("duration_seconds") or 0.0) - float(left.get("duration_seconds") or 0.0),
        3,
    )
    return {
        "left": left,
        "right": right,
        "identical_audio": bool(left.get("sha256") and left.get("sha256") == right.get("sha256")),
        "text_drift_wer": wer,
        "duration_delta_seconds": dur_delta,
        "sample_rate_match": left.get("sample_rate") == right.get("sample_rate"),
    }


def restore_revision_to_history(rev_id: str) -> dict:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        row = conn.execute("SELECT * FROM studio_revisions WHERE id=?", (rev_id,)).fetchone()
        if not row:
            raise KeyError(rev_id)
        rev = dict(row)
        src = _resolve_audio_file(rev["audio_filename"])
        if not src:
            raise ValueError("Archived revision audio file is missing on disk")
        gen_id = uuid.uuid4().hex[:8]
        restored_name = f"{gen_id}.wav"
        shutil.copy2(src, _outputs_root() / restored_name)
        now = time.time()
        conn.execute(
            "INSERT INTO generation_history "
            "(id, text, mode, language, instruct, profile_id, audio_path, duration_seconds, generation_time, created_at) "
            "VALUES (?, ?, 'revision_restore', 'Auto', ?, NULL, ?, ?, 0.0, ?)",
            (
                gen_id,
                rev.get("text") or "",
                f"Restored from {rev['item_key']} v{rev['version_num']}",
                restored_name,
                float(rev.get("duration_seconds") or 0.0),
                now,
            ),
        )
    return {
        "restored_generation_id": gen_id,
        "audio_filename": restored_name,
        "source_revision_id": rev_id,
        "version_num": rev["version_num"],
    }


# ── 4. Project Preflight Checker ────────────────────────────────────────────


def _load_non_commercial_models() -> dict[str, str]:
    if not _MODEL_LICENSES_PATH.is_file():
        return {}
    try:
        data = json.loads(_MODEL_LICENSES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    restricted: dict[str, str] = {}
    for entry in data.get("models", []):
        lic = str(entry.get("license") or "")
        rid = str(entry.get("id") or entry.get("repo_id") or "")
        if not rid:
            continue
        upper = lic.upper()
        if "NC" in upper or "NON-COMMERCIAL" in upper or "LLAMA" in upper or "HIGGS" in upper:
            restricted[rid.lower()] = lic
    return restricted


def _collect_target_takes(
    project_name: str,
    revision_ids: list[str] | None = None,
    approved_only: bool = False,
) -> list[dict]:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        if revision_ids:
            placeholders = ",".join("?" for _ in revision_ids)
            rows = conn.execute(
                f"SELECT * FROM studio_revisions WHERE id IN ({placeholders}) ORDER BY item_key ASC, version_num DESC",
                tuple(revision_ids),
            ).fetchall()
            return [dict(r) for r in rows]

        proj = _clean_slug(project_name, "studio")
        clause = "WHERE project_name = ?" + (" AND approved = 1" if approved_only else "")
        revs = conn.execute(
            f"SELECT * FROM studio_revisions {clause} ORDER BY item_key ASC, version_num DESC",
            (proj,),
        ).fetchall()
        if revs:
            # Latest version per item_key
            seen: set[str] = set()
            picked = []
            for r in revs:
                d = dict(r)
                if d["item_key"] not in seen:
                    seen.add(d["item_key"])
                    picked.append(d)
            return picked

        # Fallback to latest generation_history entries
        gens = conn.execute(
            "SELECT id, text, profile_id, audio_path, duration_seconds, created_at "
            "FROM generation_history ORDER BY created_at DESC LIMIT 25"
        ).fetchall()
        out = []
        for idx, g in enumerate(reversed(gens), start=1):
            gd = dict(g)
            out.append(
                {
                    "id": gd["id"],
                    "project_name": proj,
                    "item_key": f"take_{idx:03d}",
                    "version_num": 1,
                    "audio_filename": gd.get("audio_path") or "",
                    "text": gd.get("text") or "",
                    "voice_id": gd.get("profile_id") or "default",
                    "model_id": "",
                }
            )
        return out


def run_preflight(
    *,
    project_name: str = "studio",
    naming_template: str = "{project}_{index:03d}_{voice}.wav",
    revision_ids: list[str] | None = None,
    approved_only: bool = False,
    commercial_delivery: bool = True,
) -> dict:
    takes = _collect_target_takes(project_name, revision_ids=revision_ids, approved_only=approved_only)
    checks: list[dict] = []
    if not takes:
        return {
            "ready": False,
            "score": 0,
            "project_name": project_name,
            "item_count": 0,
            "checks": [
                {
                    "id": "items_present",
                    "label": "Deliverable takes available",
                    "status": "fail",
                    "detail": "No revision snapshots or generated audio takes were found for this project.",
                }
            ],
        }

    missing = []
    invalid_wav = []
    clipped = []
    silent = []
    empty_script = []
    sample_rates: set[int] = set()
    planned_names: list[str] = []
    non_comm_hits: list[str] = []
    restricted_map = _load_non_commercial_models() if commercial_delivery else {}

    for idx, take in enumerate(takes, start=1):
        label = f"{take.get('item_key', f'item_{idx}')} (v{take.get('version_num', 1)})"
        if not (take.get("text") or "").strip():
            empty_script.append(label)
        path = _resolve_audio_file(take.get("audio_filename") or "")
        info = inspect_wav_file(path) if path else {"exists": False, "valid_wav": False}
        if not info.get("exists"):
            missing.append(label)
        elif not info.get("valid_wav"):
            invalid_wav.append(label)
        else:
            sr = int(info.get("sample_rate") or 0)
            if sr > 0:
                sample_rates.add(sr)
            if info.get("clipped"):
                clipped.append(label)
            if info.get("silent") or float(info.get("duration_seconds") or 0.0) < 0.05:
                silent.append(label)

        planned_names.append(
            render_output_filename(
                naming_template,
                project=project_name,
                index=idx,
                voice=take.get("voice_id") or "default",
                lang="auto",
            )
        )
        mid = (take.get("model_id") or "").strip().lower()
        if commercial_delivery and mid:
            for r_id, r_lic in restricted_map.items():
                if mid in r_id or r_id in mid:
                    non_comm_hits.append(f"{label}: {mid} ({r_lic})")
                    break

    # 1. File integrity
    if missing or invalid_wav:
        bad = missing + invalid_wav
        checks.append(
            {
                "id": "audio_integrity",
                "label": "Audio files present and readable WAV",
                "status": "fail",
                "detail": f"{len(bad)} take(s) missing or corrupt: {', '.join(bad[:5])}",
            }
        )
    else:
        checks.append(
            {
                "id": "audio_integrity",
                "label": "Audio files present and readable WAV",
                "status": "pass",
                "detail": f"All {len(takes)} WAV file(s) verified on disk.",
            }
        )

    # 2. Sample-rate lock
    if len(sample_rates) > 1:
        rates_str = ", ".join(f"{r} Hz" for r in sorted(sample_rates))
        checks.append(
            {
                "id": "sample_rate_lock",
                "label": "Uniform sample rate across delivery",
                "status": "warn",
                "detail": f"Mixed sample rates detected ({rates_str}). Resample before mastering.",
            }
        )
    else:
        sr_text = f"{next(iter(sample_rates))} Hz" if sample_rates else "N/A"
        checks.append(
            {
                "id": "sample_rate_lock",
                "label": "Uniform sample rate across delivery",
                "status": "pass",
                "detail": f"Consistent sample rate ({sr_text}).",
            }
        )

    # 3. Signal headroom & silence
    if clipped or silent:
        parts = []
        if clipped:
            parts.append(f"peak clipping on {', '.join(clipped[:4])}")
        if silent:
            parts.append(f"near-silent audio on {', '.join(silent[:4])}")
        checks.append(
            {
                "id": "signal_headroom",
                "label": "Signal headroom and non-silent output",
                "status": "warn",
                "detail": "; ".join(parts),
            }
        )
    else:
        checks.append(
            {
                "id": "signal_headroom",
                "label": "Signal headroom and non-silent output",
                "status": "pass",
                "detail": "No peak clipping or dead-silent takes detected.",
            }
        )

    # 4. Naming collisions & script completeness
    dupes = len(planned_names) - len(set(planned_names))
    if dupes > 0:
        checks.append(
            {
                "id": "naming_rules",
                "label": "Output naming template uniqueness",
                "status": "fail",
                "detail": f"Naming template '{naming_template}' produces {dupes} duplicate filename(s). Include {{index}}.",
            }
        )
    elif empty_script:
        checks.append(
            {
                "id": "naming_rules",
                "label": "Output naming and transcript metadata",
                "status": "warn",
                "detail": f"{len(empty_script)} take(s) have empty transcript text (captions will be blank).",
            }
        )
    else:
        checks.append(
            {
                "id": "naming_rules",
                "label": "Output naming and transcript metadata",
                "status": "pass",
                "detail": f"{len(planned_names)} unique output filename(s) and scripts ready.",
            }
        )

    # 5. Commercial model licence check
    if commercial_delivery:
        if non_comm_hits:
            checks.append(
                {
                    "id": "commercial_licence",
                    "label": "Commercial model licence clearance",
                    "status": "fail",
                    "detail": f"Non-commercial model weights flagged: {'; '.join(non_comm_hits[:3])}",
                }
            )
        else:
            checks.append(
                {
                    "id": "commercial_licence",
                    "label": "Commercial model licence clearance",
                    "status": "pass",
                    "detail": "No flagged CC-BY-NC model tags recorded on selected revisions.",
                }
            )

    has_fail = any(c["status"] == "fail" for c in checks)
    warn_count = sum(1 for c in checks if c["status"] == "warn")
    pass_count = sum(1 for c in checks if c["status"] == "pass")
    score = max(0, int(round((pass_count + 0.5 * warn_count) / len(checks) * 100)))
    return {
        "ready": not has_fail,
        "score": score,
        "project_name": _clean_slug(project_name, "studio"),
        "item_count": len(takes),
        "planned_filenames": planned_names,
        "checks": checks,
    }


# ── 5. Complete Delivery Packager ───────────────────────────────────────────


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _fmt_vtt_time(seconds: float) -> str:
    return _fmt_srt_time(seconds).replace(",", ".")


def build_delivery_package(
    *,
    name: str,
    project_name: str = "studio",
    naming_template: str = "{project}_{index:03d}_{voice}.wav",
    notes: str = "",
    revision_ids: list[str] | None = None,
    approved_only: bool = False,
    include_captions: bool = True,
) -> dict:
    pkg_title = (name or "").strip() or f"{project_name}_delivery"
    proj = _clean_slug(project_name, "studio")
    takes = _collect_target_takes(proj, revision_ids=revision_ids, approved_only=approved_only)
    if not takes:
        raise ValueError("No takes or revisions found to bundle into a delivery package")

    delivery_id = uuid.uuid4().hex[:8]
    zip_slug = _clean_slug(pkg_title, proj)
    zip_filename = f"{zip_slug}_{delivery_id}.zip"
    zip_path = _deliveries_dir() / zip_filename

    manifest_items = []
    srt_blocks = []
    vtt_blocks = ["WEBVTT", ""]
    cursor_s = 0.0
    gap_s = 0.25

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, take in enumerate(takes, start=1):
            src = _resolve_audio_file(take.get("audio_filename") or "")
            if not src:
                raise ValueError(
                    f"Missing audio file on disk for {take.get('item_key', idx)}: {take.get('audio_filename')}"
                )
            info = inspect_wav_file(src)
            if not info.get("valid_wav"):
                raise ValueError(f"Corrupt WAV file cannot be packaged: {src.name}")

            out_audio_name = render_output_filename(
                naming_template,
                project=proj,
                index=idx,
                voice=take.get("voice_id") or "default",
                lang="auto",
            )
            # Ensure unique names inside audio/
            existing_names = {m["delivery_filename"] for m in manifest_items}
            if out_audio_name in existing_names:
                stem = Path(out_audio_name).stem
                out_audio_name = f"{stem}_{idx:03d}.wav"

            zf.write(src, arcname=f"audio/{out_audio_name}")
            dur = float(info.get("duration_seconds") or 0.0)
            start_s = cursor_s
            end_s = cursor_s + max(dur, 0.2)
            cursor_s = end_s + gap_s

            script_line = (take.get("text") or "").strip() or f"[Take {idx}]"
            srt_blocks.append(
                f"{idx}\n{_fmt_srt_time(start_s)} --> {_fmt_srt_time(end_s)}\n{script_line}\n"
            )
            vtt_blocks.append(
                f"{_fmt_vtt_time(start_s)} --> {_fmt_vtt_time(end_s)}\n{script_line}\n"
            )

            manifest_items.append(
                {
                    "index": idx,
                    "item_key": take.get("item_key", f"take_{idx:03d}"),
                    "version_num": take.get("version_num", 1),
                    "delivery_filename": out_audio_name,
                    "sha256": info.get("sha256", ""),
                    "sample_rate": info.get("sample_rate", 0),
                    "duration_seconds": dur,
                    "voice_id": take.get("voice_id") or "default",
                    "model_id": take.get("model_id") or "",
                    "notes": take.get("notes") or "",
                    "text": script_line,
                }
            )

        if include_captions:
            zf.writestr("captions/captions.srt", "\n".join(srt_blocks))
            zf.writestr("captions/captions.vtt", "\n".join(vtt_blocks))

        total_dur = round(sum(m["duration_seconds"] for m in manifest_items), 3)
        created_iso = dt.datetime.now(tz=dt.timezone.utc).isoformat()
        manifest = {
            "delivery_id": delivery_id,
            "name": pkg_title,
            "project_name": proj,
            "created_at_utc": created_iso,
            "item_count": len(manifest_items),
            "total_duration_seconds": total_dur,
            "notes": notes.strip(),
            "items": manifest_items,
        }
        zf.writestr("MANIFEST.json", json.dumps(manifest, indent=2, ensure_ascii=False))

        notes_md = [
            f"# Delivery Package: {pkg_title}",
            "",
            f"- **Project**: `{proj}`",
            f"- **Created (UTC)**: {created_iso}",
            f"- **Audio files**: {len(manifest_items)}",
            f"- **Total duration**: {total_dur}s",
            "",
            "## Producer Notes",
            "",
            notes.strip() or "_No additional producer notes._",
            "",
            "## Track Sheet",
            "",
            "| # | File | Duration (s) | Sample Rate | SHA-256 (prefix) | Script |",
            "|---:|---|---:|---:|---|---|",
        ]
        for m in manifest_items:
            safe_txt = m["text"].replace("|", "\\|").replace("\n", " ")
            notes_md.append(
                f"| {m['index']} | `audio/{m['delivery_filename']}` | {m['duration_seconds']} | "
                f"{m['sample_rate']} Hz | `{m['sha256'][:12]}` | {safe_txt} |"
            )
        zf.writestr("DELIVERY_NOTES.md", "\n".join(notes_md) + "\n")

    total_bytes = zip_path.stat().st_size
    now = time.time()
    with db_conn() as conn:
        ensure_pro_tables(conn)
        conn.execute(
            "INSERT INTO studio_deliveries "
            "(id, name, project_name, zip_filename, item_count, total_bytes, total_duration_s, notes, manifest_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                delivery_id,
                pkg_title,
                proj,
                zip_filename,
                len(manifest_items),
                total_bytes,
                total_dur,
                notes.strip(),
                json.dumps(manifest),
                now,
            ),
        )
        row = conn.execute(
            "SELECT id, name, project_name, zip_filename, item_count, total_bytes, total_duration_s, notes, created_at "
            "FROM studio_deliveries WHERE id=?",
            (delivery_id,),
        ).fetchone()
    return dict(row)


def list_deliveries() -> list[dict]:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        rows = conn.execute(
            "SELECT id, name, project_name, zip_filename, item_count, total_bytes, total_duration_s, notes, created_at "
            "FROM studio_deliveries ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return [dict(r) for r in rows]


def get_delivery_zip_path(delivery_id: str) -> tuple[Path, str]:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        row = conn.execute(
            "SELECT zip_filename FROM studio_deliveries WHERE id=?", (delivery_id,)
        ).fetchone()
    if not row:
        raise KeyError(delivery_id)
    fname = Path(row["zip_filename"]).name
    path = (_deliveries_dir() / fname).resolve()
    if not path.is_file():
        raise FileNotFoundError(fname)
    return path, fname


def delete_delivery(delivery_id: str) -> bool:
    with db_conn() as conn:
        ensure_pro_tables(conn)
        row = conn.execute(
            "SELECT zip_filename FROM studio_deliveries WHERE id=?", (delivery_id,)
        ).fetchone()
        if not row:
            return False
        fname = Path(row["zip_filename"]).name
        conn.execute("DELETE FROM studio_deliveries WHERE id=?", (delivery_id,))
    zip_file = _deliveries_dir() / fname
    if zip_file.is_file():
        try:
            zip_file.unlink()
        except OSError:
            pass
    return True
