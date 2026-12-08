// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>

import { apiJson, apiPath, audioUrl } from '@/lib/api/client';

export interface RecentGenerationItem {
  id: string;
  text: string;
  language: string;
  profile_id: string | null;
  audio_path: string;
  duration_seconds: number;
  created_at: number;
}

export interface StudioOverview {
  workers_total: number;
  workers_online: number;
  batch_rules: number;
  batch_reports: number;
  revisions_total: number;
  revisions_approved: number;
  deliveries_total: number;
  recent_generations: RecentGenerationItem[];
}

export interface RemoteWorker {
  id: string;
  name: string;
  base_url: string;
  has_token: boolean;
  enabled: boolean;
  status: 'online' | 'offline' | 'unknown' | string;
  gpu_name: string;
  vram_gb: number;
  latency_ms: number | null;
  last_error: string;
  last_checked_at: number | null;
  created_at: number;
}

export interface DispatchedLineItem {
  index: number;
  status: 'succeeded' | 'failed' | string;
  worker_id: string;
  worker_name: string;
  generation_id?: string;
  audio_filename?: string;
  duration_seconds?: number;
  generation_time?: number;
  error?: string;
  text: string;
}

export interface RemoteDispatchResponse {
  report_id: string;
  total_items: number;
  succeeded_items: number;
  failed_items: number;
  total_duration_s: number;
  results: DispatchedLineItem[];
}

export interface BatchRule {
  id: string;
  name: string;
  project_name: string;
  output_subdir: string;
  naming_template: string;
  default_voice: string;
  default_language: string;
  commercial_only: boolean;
  auto_preflight: boolean;
  created_at: number;
  updated_at: number;
}

export interface BatchReportSummary {
  id: string;
  title: string;
  project_name: string;
  rule_id: string | null;
  total_items: number;
  succeeded_items: number;
  failed_items: number;
  total_duration_s: number;
  created_at: number;
}

export interface StudioRevision {
  id: string;
  project_name: string;
  item_key: string;
  version_num: number;
  generation_id: string | null;
  audio_filename: string;
  sha256: string;
  sample_rate: number;
  duration_seconds: number;
  text: string;
  voice_id: string;
  model_id: string;
  notes: string;
  approved: boolean;
  created_at: number;
}

export interface RevisionCompareResult {
  left: StudioRevision;
  right: StudioRevision;
  identical_audio: boolean;
  text_drift_wer: number;
  duration_delta_seconds: number;
  sample_rate_match: boolean;
}

export interface PreflightCheck {
  id: string;
  label: string;
  status: 'pass' | 'warn' | 'fail';
  detail: string;
}

export interface PreflightResult {
  ready: boolean;
  score: number;
  project_name: string;
  item_count: number;
  planned_filenames?: string[];
  checks: PreflightCheck[];
}

export interface StudioDelivery {
  id: string;
  name: string;
  project_name: string;
  zip_filename: string;
  item_count: number;
  total_bytes: number;
  total_duration_s: number;
  notes: string;
  created_at: number;
}

export function fetchProOverview(): Promise<StudioOverview> {
  return apiJson<StudioOverview>('/pro/overview');
}

export async function fetchWorkers(): Promise<RemoteWorker[]> {
  const res = await apiJson<{ workers: RemoteWorker[] }>('/pro/workers');
  return res.workers;
}

export function createWorker(payload: {
  name: string;
  base_url: string;
  api_token?: string;
  enabled?: boolean;
}): Promise<RemoteWorker> {
  return apiJson<RemoteWorker>('/pro/workers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function patchWorker(
  workerId: string,
  payload: { name?: string; base_url?: string; api_token?: string; enabled?: boolean },
): Promise<RemoteWorker> {
  return apiJson<RemoteWorker>(`/pro/workers/${encodeURIComponent(workerId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteWorker(workerId: string): Promise<{ deleted: boolean; id: string }> {
  return apiJson<{ deleted: boolean; id: string }>(`/pro/workers/${encodeURIComponent(workerId)}`, {
    method: 'DELETE',
  });
}

export function probeWorker(workerId: string): Promise<RemoteWorker> {
  return apiJson<RemoteWorker>(`/pro/workers/${encodeURIComponent(workerId)}/probe`, {
    method: 'POST',
  });
}

export function dispatchRemoteTts(payload: {
  lines: string[];
  voice: string;
  model?: string;
  language?: string;
  project_name: string;
  rule_id?: string | null;
}): Promise<RemoteDispatchResponse> {
  return apiJson<RemoteDispatchResponse>('/pro/workers/dispatch-tts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchBatchRules(): Promise<BatchRule[]> {
  const res = await apiJson<{ rules: BatchRule[] }>('/pro/batch-rules');
  return res.rules;
}

export function saveBatchRule(payload: {
  rule_id?: string | null;
  name: string;
  naming_template: string;
  project_name: string;
  output_subdir?: string;
  default_voice?: string;
  default_language?: string;
  commercial_only?: boolean;
  auto_preflight?: boolean;
}): Promise<BatchRule> {
  return apiJson<BatchRule>('/pro/batch-rules', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteBatchRule(ruleId: string): Promise<{ deleted: boolean; id: string }> {
  return apiJson<{ deleted: boolean; id: string }>(
    `/pro/batch-rules/${encodeURIComponent(ruleId)}`,
    { method: 'DELETE' },
  );
}

export async function previewBatchNames(payload: {
  naming_template: string;
  project_name: string;
  count?: number;
  voice?: string;
  language?: string;
}): Promise<string[]> {
  const res = await apiJson<{ filenames: string[] }>('/pro/batch-rules/preview-names', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return res.filenames;
}

export async function fetchBatchReports(): Promise<BatchReportSummary[]> {
  const res = await apiJson<{ reports: BatchReportSummary[] }>('/pro/batch-reports');
  return res.reports;
}

export function generateBatchReport(payload: {
  title: string;
  project_name: string;
  rule_id?: string | null;
  limit?: number;
}): Promise<BatchReportSummary> {
  return apiJson<BatchReportSummary>('/pro/batch-reports/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function batchReportExportUrl(reportId: string, fmt: 'json' | 'csv' | 'md'): string {
  return apiPath(`/pro/batch-reports/${encodeURIComponent(reportId)}/export?fmt=${fmt}`);
}

export async function fetchRevisions(params?: {
  project_name?: string;
  approved_only?: boolean;
}): Promise<StudioRevision[]> {
  const qs = new URLSearchParams();
  if (params?.project_name) qs.set('project_name', params.project_name);
  if (params?.approved_only) qs.set('approved_only', 'true');
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  const res = await apiJson<{ revisions: StudioRevision[] }>(`/pro/revisions${suffix}`);
  return res.revisions;
}

export function createRevision(payload: {
  project_name: string;
  item_key: string;
  generation_id?: string | null;
  audio_filename?: string;
  text?: string;
  voice_id?: string;
  model_id?: string;
  notes?: string;
  approved?: boolean;
}): Promise<StudioRevision> {
  return apiJson<StudioRevision>('/pro/revisions', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function patchRevision(
  revId: string,
  payload: { notes?: string; approved?: boolean },
): Promise<StudioRevision> {
  return apiJson<StudioRevision>(`/pro/revisions/${encodeURIComponent(revId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteRevision(revId: string): Promise<{ deleted: boolean; id: string }> {
  return apiJson<{ deleted: boolean; id: string }>(`/pro/revisions/${encodeURIComponent(revId)}`, {
    method: 'DELETE',
  });
}

export function compareRevisions(
  leftId: string,
  rightId: string,
): Promise<RevisionCompareResult> {
  const qs = new URLSearchParams({ left_id: leftId, right_id: rightId });
  return apiJson<RevisionCompareResult>(`/pro/revisions/compare?${qs.toString()}`);
}

export function restoreRevision(revId: string): Promise<{
  restored_generation_id: string;
  audio_filename: string;
  source_revision_id: string;
  version_num: number;
}> {
  return apiJson(`/pro/revisions/${encodeURIComponent(revId)}/restore`, {
    method: 'POST',
  });
}

export function runPreflight(payload: {
  project_name: string;
  naming_template: string;
  approved_only?: boolean;
  commercial_delivery?: boolean;
}): Promise<PreflightResult> {
  return apiJson<PreflightResult>('/pro/preflight', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchDeliveries(): Promise<StudioDelivery[]> {
  const res = await apiJson<{ deliveries: StudioDelivery[] }>('/pro/deliveries');
  return res.deliveries;
}

export function createDelivery(payload: {
  name: string;
  project_name: string;
  naming_template: string;
  notes?: string;
  approved_only?: boolean;
  include_captions?: boolean;
}): Promise<StudioDelivery> {
  return apiJson<StudioDelivery>('/pro/deliveries', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deliveryDownloadUrl(deliveryId: string): string {
  return apiPath(`/pro/deliveries/${encodeURIComponent(deliveryId)}/download`);
}

export function deleteDelivery(deliveryId: string): Promise<{ deleted: boolean; id: string }> {
  return apiJson<{ deleted: boolean; id: string }>(
    `/pro/deliveries/${encodeURIComponent(deliveryId)}`,
    { method: 'DELETE' },
  );
}

export function studioAudioUrl(filename: string): string {
  return audioUrl(filename);
}
