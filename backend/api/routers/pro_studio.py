# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>
"""FastAPI router for Studio Production & Multi-GPU Worker capabilities (/pro/*)."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from api.dependencies import require_consumer_reads_admin_writes
from services import pro_studio

router = APIRouter(
    prefix="/pro",
    tags=["Pro Studio"],
    dependencies=[Depends(require_consumer_reads_admin_writes)],
)


# ── Request models ──────────────────────────────────────────────────────────


class WorkerCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    base_url: str = Field(..., min_length=7, max_length=500)
    api_token: str = Field(default="", max_length=500)
    enabled: bool = True


class WorkerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=500)
    api_token: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None


class RemoteDispatchRequest(BaseModel):
    lines: list[str] = Field(..., min_length=1, max_length=500)
    voice: str = "default"
    model: str = "tts-1"
    language: str = "Auto"
    project_name: str = "remote_batch"
    rule_id: str | None = None


class BatchRuleSaveRequest(BaseModel):
    rule_id: str | None = None
    name: str = Field(..., min_length=1, max_length=120)
    naming_template: str = Field(default="{project}_{index:03d}_{voice}.wav", max_length=240)
    project_name: str = Field(default="studio", max_length=80)
    output_subdir: str = Field(default="", max_length=80)
    default_voice: str = Field(default="default", max_length=80)
    default_language: str = Field(default="Auto", max_length=40)
    commercial_only: bool = False
    auto_preflight: bool = True


class BatchPreviewRequest(BaseModel):
    naming_template: str = "{project}_{index:03d}_{voice}.wav"
    project_name: str = "studio"
    count: int = Field(default=3, ge=1, le=25)
    voice: str = "default"
    language: str = "Auto"


class BatchReportGenerateRequest(BaseModel):
    title: str = "Production Batch Report"
    project_name: str = "studio"
    rule_id: str | None = None
    limit: int = Field(default=50, ge=1, le=500)


class RevisionCreateRequest(BaseModel):
    project_name: str = "studio"
    item_key: str = "line_001"
    generation_id: str | None = None
    audio_filename: str = ""
    text: str = ""
    voice_id: str = ""
    model_id: str = ""
    notes: str = ""
    approved: bool = False


class RevisionUpdateRequest(BaseModel):
    notes: str | None = None
    approved: bool | None = None


class PreflightRequest(BaseModel):
    project_name: str = "studio"
    naming_template: str = "{project}_{index:03d}_{voice}.wav"
    revision_ids: list[str] | None = None
    approved_only: bool = False
    commercial_delivery: bool = True


class DeliveryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    project_name: str = "studio"
    naming_template: str = "{project}_{index:03d}_{voice}.wav"
    notes: str = ""
    revision_ids: list[str] | None = None
    approved_only: bool = False
    include_captions: bool = True


# ── 0. Overview ─────────────────────────────────────────────────────────────


@router.get("/overview")
async def get_overview():
    return pro_studio.get_studio_overview()


# ── 1. Remote GPU Workers ───────────────────────────────────────────────────


@router.get("/workers")
async def list_workers():
    return {"workers": pro_studio.list_workers()}


@router.post("/workers")
async def create_worker(body: WorkerCreateRequest):
    try:
        return pro_studio.add_worker(
            name=body.name,
            base_url=body.base_url,
            api_token=body.api_token,
            enabled=body.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/workers/{worker_id}")
async def patch_worker(worker_id: str, body: WorkerUpdateRequest):
    try:
        return pro_studio.update_worker(
            worker_id,
            name=body.name,
            base_url=body.base_url,
            api_token=body.api_token,
            enabled=body.enabled,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Worker not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/workers/{worker_id}")
async def remove_worker(worker_id: str):
    if not pro_studio.delete_worker(worker_id):
        raise HTTPException(status_code=404, detail="Worker not found")
    return {"deleted": True, "id": worker_id}


@router.post("/workers/{worker_id}/probe")
async def probe_worker_endpoint(worker_id: str):
    try:
        return await asyncio.to_thread(pro_studio.probe_worker, worker_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Worker not found") from exc


@router.post("/workers/dispatch-tts")
async def dispatch_tts_endpoint(body: RemoteDispatchRequest):
    try:
        return await asyncio.to_thread(
            pro_studio.dispatch_remote_tts,
            body.lines,
            voice=body.voice,
            model=body.model,
            language=body.language,
            project_name=body.project_name,
            rule_id=body.rule_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ── 2. Batch Automation Rules & Reports ─────────────────────────────────────


@router.get("/batch-rules")
async def get_batch_rules():
    return {"rules": pro_studio.list_batch_rules()}


@router.post("/batch-rules")
async def upsert_batch_rule(body: BatchRuleSaveRequest):
    try:
        return pro_studio.save_batch_rule(
            rule_id=body.rule_id,
            name=body.name,
            naming_template=body.naming_template,
            project_name=body.project_name,
            output_subdir=body.output_subdir,
            default_voice=body.default_voice,
            default_language=body.default_language,
            commercial_only=body.commercial_only,
            auto_preflight=body.auto_preflight,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/batch-rules/{rule_id}")
async def remove_batch_rule(rule_id: str):
    if not pro_studio.delete_batch_rule(rule_id):
        raise HTTPException(status_code=404, detail="Batch rule not found")
    return {"deleted": True, "id": rule_id}


@router.post("/batch-rules/preview-names")
async def preview_rule_names(body: BatchPreviewRequest):
    return {
        "filenames": pro_studio.preview_batch_names(
            body.naming_template,
            project=body.project_name,
            count=body.count,
            voice=body.voice,
            lang=body.language,
        )
    }


@router.get("/batch-reports")
async def get_batch_reports():
    return {"reports": pro_studio.list_batch_reports()}


@router.post("/batch-reports/generate")
async def create_batch_report(body: BatchReportGenerateRequest):
    return pro_studio.generate_batch_report_from_history(
        title=body.title,
        project_name=body.project_name,
        rule_id=body.rule_id,
        limit=body.limit,
    )


@router.get("/batch-reports/{report_id}")
async def read_batch_report(report_id: str):
    try:
        return pro_studio.get_batch_report(report_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Batch report not found") from exc


@router.get("/batch-reports/{report_id}/export")
async def export_batch_report_endpoint(
    report_id: str,
    fmt: str = Query(default="json", pattern="^(json|csv|md|markdown)$"),
):
    try:
        content, media_type, filename = pro_studio.export_batch_report(report_id, fmt=fmt)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Batch report not found") from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── 3. Approved Revision Vault ──────────────────────────────────────────────


@router.get("/revisions/compare")
async def compare_two_revisions(left_id: str = Query(...), right_id: str = Query(...)):
    try:
        return pro_studio.compare_revisions(left_id, right_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/revisions")
async def get_revisions(
    project_name: str | None = None,
    item_key: str | None = None,
    approved_only: bool = False,
):
    return {
        "revisions": pro_studio.list_revisions(
            project_name=project_name,
            item_key=item_key,
            approved_only=approved_only,
        )
    }


@router.post("/revisions")
async def snapshot_revision(body: RevisionCreateRequest):
    try:
        return pro_studio.create_revision(
            project_name=body.project_name,
            item_key=body.item_key,
            generation_id=body.generation_id,
            audio_filename=body.audio_filename,
            text=body.text,
            voice_id=body.voice_id,
            model_id=body.model_id,
            notes=body.notes,
            approved=body.approved,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/revisions/{rev_id}")
async def patch_revision(rev_id: str, body: RevisionUpdateRequest):
    try:
        return pro_studio.update_revision(rev_id, notes=body.notes, approved=body.approved)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Revision not found") from exc


@router.delete("/revisions/{rev_id}")
async def remove_revision(rev_id: str):
    if not pro_studio.delete_revision(rev_id):
        raise HTTPException(status_code=404, detail="Revision not found")
    return {"deleted": True, "id": rev_id}


@router.post("/revisions/{rev_id}/restore")
async def restore_revision_endpoint(rev_id: str):
    try:
        return pro_studio.restore_revision_to_history(rev_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Revision not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ── 4. Project Preflight QC ─────────────────────────────────────────────────


@router.post("/preflight")
async def execute_preflight(body: PreflightRequest):
    return await asyncio.to_thread(
        pro_studio.run_preflight,
        project_name=body.project_name,
        naming_template=body.naming_template,
        revision_ids=body.revision_ids,
        approved_only=body.approved_only,
        commercial_delivery=body.commercial_delivery,
    )


# ── 5. Complete Delivery Packager ───────────────────────────────────────────


@router.get("/deliveries")
async def get_deliveries():
    return {"deliveries": pro_studio.list_deliveries()}


@router.post("/deliveries")
async def create_delivery(body: DeliveryCreateRequest):
    try:
        return await asyncio.to_thread(
            pro_studio.build_delivery_package,
            name=body.name,
            project_name=body.project_name,
            naming_template=body.naming_template,
            notes=body.notes,
            revision_ids=body.revision_ids,
            approved_only=body.approved_only,
            include_captions=body.include_captions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/deliveries/{delivery_id}/download")
async def download_delivery_zip(delivery_id: str):
    try:
        zip_path, fname = pro_studio.get_delivery_zip_path(delivery_id)
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Delivery archive not found") from exc
    return FileResponse(path=str(zip_path), media_type="application/zip", filename=fname)


@router.delete("/deliveries/{delivery_id}")
async def remove_delivery(delivery_id: str):
    if not pro_studio.delete_delivery(delivery_id):
        raise HTTPException(status_code=404, detail="Delivery not found")
    return {"deleted": True, "id": delivery_id}
