// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>

import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  ActivityIcon,
  CheckCircle2Icon,
  CpuIcon,
  DownloadIcon,
  FolderCogIcon,
  GitCompareArrowsIcon,
  PackageCheckIcon,
  RefreshCwIcon,
  RotateCcwIcon,
  ServerIcon,
  ShieldCheckIcon,
  Trash2Icon,
  TriangleAlertIcon,
  XCircleIcon,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { WorkspaceHeader } from '@/components/app-shell/workspace-header';
import { describeError } from '@/lib/api/client';
import {
  batchReportExportUrl,
  compareRevisions,
  createDelivery,
  createRevision,
  createWorker,
  deleteBatchRule,
  deleteDelivery,
  deleteRevision,
  deleteWorker,
  deliveryDownloadUrl,
  dispatchRemoteTts,
  fetchBatchReports,
  fetchBatchRules,
  fetchDeliveries,
  fetchProOverview,
  fetchRevisions,
  fetchWorkers,
  generateBatchReport,
  patchRevision,
  patchWorker,
  previewBatchNames,
  probeWorker,
  restoreRevision,
  runPreflight,
  saveBatchRule,
  studioAudioUrl,
  type BatchReportSummary,
  type BatchRule,
  type PreflightResult,
  type RemoteDispatchResponse,
  type RemoteWorker,
  type RevisionCompareResult,
  type StudioDelivery,
  type StudioOverview,
  type StudioRevision,
} from './pro-api';
import './pro-page.css';

type ProStationId = 'workers' | 'automation' | 'revisions' | 'preflight' | 'delivery';

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ProPage() {
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState<ProStationId>('workers');
  const [overview, setOverview] = useState<StudioOverview | null>(null);
  const [workers, setWorkers] = useState<RemoteWorker[]>([]);
  const [rules, setRules] = useState<BatchRule[]>([]);
  const [reports, setReports] = useState<BatchReportSummary[]>([]);
  const [revisions, setRevisions] = useState<StudioRevision[]>([]);
  const [deliveries, setDeliveries] = useState<StudioDelivery[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Station 1: Remote GPU Workers state
  const [workerName, setWorkerName] = useState('');
  const [workerUrl, setWorkerUrl] = useState('http://127.0.0.1:8000');
  const [workerToken, setWorkerToken] = useState('');
  const [dispatchProject, setDispatchProject] = useState('remote_batch');
  const [dispatchVoice, setDispatchVoice] = useState('default');
  const [dispatchRuleId, setDispatchRuleId] = useState('');
  const [dispatchLines, setDispatchLines] = useState('');
  const [dispatchResult, setDispatchResult] = useState<RemoteDispatchResponse | null>(null);

  // Station 2: Batch Automation Rules & Reports state
  const [editingRuleId, setEditingRuleId] = useState<string | null>(null);
  const [ruleName, setRuleName] = useState('');
  const [ruleProject, setRuleProject] = useState('studio');
  const [ruleSubdir, setRuleSubdir] = useState('');
  const [ruleTemplate, setRuleTemplate] = useState('{project}_{index:03d}_{voice}_{lang}.wav');
  const [ruleVoice, setRuleVoice] = useState('default');
  const [ruleLang, setRuleLang] = useState('Auto');
  const [ruleCommercial, setRuleCommercial] = useState(false);
  const [ruleAutoPreflight, setRuleAutoPreflight] = useState(true);
  const [previewNames, setPreviewNames] = useState<string[]>([]);
  const [reportTitle, setReportTitle] = useState('Session Batch Report');

  // Station 3: Revision Vault state
  const [revProject, setRevProject] = useState('studio');
  const [revItemKey, setRevItemKey] = useState('line_001');
  const [revGenId, setRevGenId] = useState('');
  const [revAudioFile, setRevAudioFile] = useState('');
  const [revText, setRevText] = useState('');
  const [revVoice, setRevVoice] = useState('default');
  const [revModel, setRevModel] = useState('');
  const [revNotes, setRevNotes] = useState('');
  const [revApproved, setRevApproved] = useState(true);
  const [filterApprovedOnly, setFilterApprovedOnly] = useState(false);
  const [compareLeftId, setCompareLeftId] = useState('');
  const [compareRightId, setCompareRightId] = useState('');
  const [compareData, setCompareData] = useState<RevisionCompareResult | null>(null);

  // Station 4: Preflight QC state
  const [pfProject, setPfProject] = useState('studio');
  const [pfTemplate, setPfTemplate] = useState('{project}_{index:03d}_{voice}.wav');
  const [pfApprovedOnly, setPfApprovedOnly] = useState(false);
  const [pfCommercial, setPfCommercial] = useState(true);
  const [preflightResult, setPreflightResult] = useState<PreflightResult | null>(null);

  // Station 5: Delivery Packager state
  const [pkgName, setPkgName] = useState('Master_Delivery_v1');
  const [pkgProject, setPkgProject] = useState('studio');
  const [pkgTemplate, setPkgTemplate] = useState('{project}_{index:03d}_{voice}.wav');
  const [pkgNotes, setPkgNotes] = useState('');
  const [pkgApprovedOnly, setPkgApprovedOnly] = useState(false);
  const [pkgCaptions, setPkgCaptions] = useState(true);

  const loadAll = useCallback(async () => {
    setBusy(true);
    setErrorMsg(null);
    try {
      const [ov, wk, rl, rp, rv, dl] = await Promise.all([
        fetchProOverview(),
        fetchWorkers(),
        fetchBatchRules(),
        fetchBatchReports(),
        fetchRevisions({ approved_only: filterApprovedOnly }),
        fetchDeliveries(),
      ]);
      setOverview(ov);
      setWorkers(wk);
      setRules(rl);
      setReports(rp);
      setRevisions(rv);
      setDeliveries(dl);
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }, [filterApprovedOnly]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // ── Handlers: Station 1 (Remote GPU Workers) ───────────────────────────────
  async function handleAddWorker(e: FormEvent) {
    e.preventDefault();
    if (!workerName.trim() || !workerUrl.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await createWorker({
        name: workerName.trim(),
        base_url: workerUrl.trim(),
        api_token: workerToken.trim(),
        enabled: true,
      });
      setWorkerName('');
      setWorkerToken('');
      setNotice(t('proPage.notice_worker_saved'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleProbeWorker(id: string) {
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await probeWorker(id);
      setWorkers((prev) => prev.map((w) => (w.id === id ? updated : w)));
      const ov = await fetchProOverview();
      setOverview(ov);
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleWorker(w: RemoteWorker) {
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await patchWorker(w.id, { enabled: !w.enabled });
      setWorkers((prev) => prev.map((item) => (item.id === w.id ? updated : item)));
      const ov = await fetchProOverview();
      setOverview(ov);
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteWorker(id: string) {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteWorker(id);
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDispatchBatch(e: FormEvent) {
    e.preventDefault();
    const lines = dispatchLines
      .split('\n')
      .map((ln) => ln.trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      const res = await dispatchRemoteTts({
        lines,
        voice: dispatchVoice.trim() || 'default',
        project_name: dispatchProject.trim() || 'remote_batch',
        rule_id: dispatchRuleId || null,
      });
      setDispatchResult(res);
      setNotice(t('proPage.notice_dispatch_done'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  // ── Handlers: Station 2 (Batch Automation) ─────────────────────────────────
  async function handlePreviewRuleNames() {
    setErrorMsg(null);
    try {
      const names = await previewBatchNames({
        naming_template: ruleTemplate,
        project_name: ruleProject,
        count: 3,
        voice: ruleVoice,
        language: ruleLang,
      });
      setPreviewNames(names);
    } catch (err) {
      setErrorMsg(describeError(err));
    }
  }

  async function handleSaveRule(e: FormEvent) {
    e.preventDefault();
    if (!ruleName.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await saveBatchRule({
        rule_id: editingRuleId,
        name: ruleName.trim(),
        naming_template: ruleTemplate.trim(),
        project_name: ruleProject.trim() || 'studio',
        output_subdir: ruleSubdir.trim(),
        default_voice: ruleVoice.trim() || 'default',
        default_language: ruleLang.trim() || 'Auto',
        commercial_only: ruleCommercial,
        auto_preflight: ruleAutoPreflight,
      });
      setEditingRuleId(null);
      setRuleName('');
      setNotice(t('proPage.notice_rule_saved'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  function loadRuleIntoForm(rule: BatchRule) {
    setEditingRuleId(rule.id);
    setRuleName(rule.name);
    setRuleProject(rule.project_name);
    setRuleSubdir(rule.output_subdir);
    setRuleTemplate(rule.naming_template);
    setRuleVoice(rule.default_voice);
    setRuleLang(rule.default_language);
    setRuleCommercial(rule.commercial_only);
    setRuleAutoPreflight(rule.auto_preflight);
  }

  async function handleDeleteRule(id: string) {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteBatchRule(id);
      if (editingRuleId === id) setEditingRuleId(null);
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateReport() {
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await generateBatchReport({
        title: reportTitle.trim() || 'Session Batch Report',
        project_name: ruleProject.trim() || 'studio',
        rule_id: editingRuleId,
        limit: 50,
      });
      setNotice(t('proPage.notice_report_ready'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  // ── Handlers: Station 3 (Approved Revision Vault) ──────────────────────────
  async function handleCreateRevision(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await createRevision({
        project_name: revProject.trim() || 'studio',
        item_key: revItemKey.trim() || 'line_001',
        generation_id: revGenId || null,
        audio_filename: revAudioFile.trim(),
        text: revText,
        voice_id: revVoice.trim(),
        model_id: revModel.trim(),
        notes: revNotes,
        approved: revApproved,
      });
      setRevNotes('');
      setNotice(t('proPage.notice_revision_saved'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleApproved(rev: StudioRevision) {
    setBusy(true);
    setErrorMsg(null);
    try {
      await patchRevision(rev.id, { approved: !rev.approved });
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRestoreRevision(revId: string) {
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await restoreRevision(revId);
      setNotice(t('proPage.notice_revision_restored'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteRevision(revId: string) {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteRevision(revId);
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCompareRevisions() {
    if (!compareLeftId || !compareRightId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await compareRevisions(compareLeftId, compareRightId);
      setCompareData(res);
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  // ── Handlers: Station 4 (Preflight QC) ─────────────────────────────────────
  async function handleRunPreflight(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await runPreflight({
        project_name: pfProject.trim() || 'studio',
        naming_template: pfTemplate.trim() || '{project}_{index:03d}_{voice}.wav',
        approved_only: pfApprovedOnly,
        commercial_delivery: pfCommercial,
      });
      setPreflightResult(res);
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  // ── Handlers: Station 5 (Delivery Packager) ────────────────────────────────
  async function handleBuildDelivery(e: FormEvent) {
    e.preventDefault();
    if (!pkgName.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await createDelivery({
        name: pkgName.trim(),
        project_name: pkgProject.trim() || 'studio',
        naming_template: pkgTemplate.trim() || '{project}_{index:03d}_{voice}.wav',
        notes: pkgNotes,
        approved_only: pkgApprovedOnly,
        include_captions: pkgCaptions,
      });
      setNotice(t('proPage.notice_delivery_built'));
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteDelivery(id: string) {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteDelivery(id);
      await loadAll();
    } catch (err) {
      setErrorMsg(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  const stations: Array<{ id: ProStationId; label: string; icon: typeof ServerIcon }> = [
    { id: 'workers', label: t('proPage.tab_workers'), icon: ServerIcon },
    { id: 'automation', label: t('proPage.tab_automation'), icon: FolderCogIcon },
    { id: 'revisions', label: t('proPage.tab_revisions'), icon: GitCompareArrowsIcon },
    { id: 'preflight', label: t('proPage.tab_preflight'), icon: ShieldCheckIcon },
    { id: 'delivery', label: t('proPage.tab_delivery'), icon: PackageCheckIcon },
  ];

  return (
    <div className="pro-page">
      <WorkspaceHeader>
        <div className="pro-header-bar">
          <div className="pro-header-title">
            <h1 className="text-sm font-medium">{t('proPage.title')}</h1>
            <span className="pro-open-badge">{t('proPage.local_studio_badge')}</span>
          </div>
          <button
            type="button"
            className="pro-btn pro-btn--ghost"
            onClick={() => void loadAll()}
            disabled={busy}
          >
            <RefreshCwIcon className="size-3.5" aria-hidden="true" />
            <span>{t('proPage.refresh')}</span>
          </button>
        </div>
      </WorkspaceHeader>

      <div className="pro-page-scroll">
        <div className="pro-console">
          <header className="pro-hero-strip">
            <div>
              <p className="pro-kicker">{t('proPage.features_title')}</p>
              <h2 className="pro-console-heading">{t('proPage.console_heading')}</h2>
              <p className="pro-console-subtitle">{t('proPage.console_subtitle')}</p>
            </div>
            <div className="pro-telemetry-grid" aria-label={t('proPage.telemetry_label')}>
              <div className="pro-metric">
                <span>{t('proPage.metric_workers')}</span>
                <strong>
                  {overview ? `${overview.workers_online}/${overview.workers_total}` : '0/0'}
                </strong>
              </div>
              <div className="pro-metric">
                <span>{t('proPage.metric_rules')}</span>
                <strong>{overview?.batch_rules ?? 0}</strong>
              </div>
              <div className="pro-metric">
                <span>{t('proPage.metric_revisions')}</span>
                <strong>
                  {overview ? `${overview.revisions_approved}/${overview.revisions_total}` : '0/0'}
                </strong>
              </div>
              <div className="pro-metric">
                <span>{t('proPage.metric_deliveries')}</span>
                <strong>{overview?.deliveries_total ?? 0}</strong>
              </div>
            </div>
          </header>

          {errorMsg && (
            <div className="pro-banner pro-banner--error" role="alert">
              <XCircleIcon className="size-4 shrink-0" aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          )}
          {notice && (
            <div className="pro-banner pro-banner--ok" role="status">
              <CheckCircle2Icon className="size-4 shrink-0" aria-hidden="true" />
              <span>{notice}</span>
            </div>
          )}

          <div
            className="pro-tablist"
            role="tablist"
            aria-label={t('proPage.stations_label')}
          >
            {stations.map(({ id, label, icon: Icon }) => {
              const selected = activeTab === id;
              return (
                <button
                  key={id}
                  id={`pro-tab-${id}`}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  aria-controls={`pro-panel-${id}`}
                  className={`pro-tab${selected ? ' pro-tab--active' : ''}`}
                  onClick={() => setActiveTab(id)}
                >
                  <Icon className="size-4" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>

          {/* ── STATION 1: REMOTE GPU WORKERS ─────────────────────────────── */}
          {activeTab === 'workers' && (
            <section
              id="pro-panel-workers"
              role="tabpanel"
              aria-labelledby="pro-tab-workers"
              className="pro-station"
            >
              <div className="pro-station-intro">
                <h3>{t('proPage.workers_heading')}</h3>
                <p>{t('proPage.workers_body')}</p>
              </div>

              <div className="pro-two-col">
                <form className="pro-panel" onSubmit={(e) => void handleAddWorker(e)}>
                  <h4>{t('proPage.worker_add_title')}</h4>
                  <label className="pro-field">
                    <span>{t('proPage.worker_name_label')}</span>
                    <input
                      type="text"
                      value={workerName}
                      onChange={(e) => setWorkerName(e.target.value)}
                      placeholder="RTX-4090-LAN"
                      required
                    />
                  </label>
                  <label className="pro-field">
                    <span>{t('proPage.worker_url_label')}</span>
                    <input
                      type="url"
                      value={workerUrl}
                      onChange={(e) => setWorkerUrl(e.target.value)}
                      placeholder="http://192.168.1.50:8000"
                      required
                    />
                  </label>
                  <label className="pro-field">
                    <span>{t('proPage.worker_token_label')}</span>
                    <input
                      type="password"
                      value={workerToken}
                      onChange={(e) => setWorkerToken(e.target.value)}
                      placeholder="Optional Bearer API key"
                    />
                  </label>
                  <button type="submit" className="pro-btn pro-btn--primary" disabled={busy}>
                    <CpuIcon className="size-3.5" aria-hidden="true" />
                    <span>{t('proPage.worker_add_action')}</span>
                  </button>
                </form>

                <div className="pro-panel">
                  <h4>{t('proPage.worker_pool_title')}</h4>
                  {workers.length === 0 ? (
                    <p className="pro-empty">{t('proPage.workers_empty')}</p>
                  ) : (
                    <ul className="pro-list">
                      {workers.map((w) => (
                        <li key={w.id} className="pro-list-item">
                          <div className="pro-list-main">
                            <div className="pro-row-head">
                              <span
                                className={`pro-led pro-led--${w.status === 'online' ? 'ok' : w.status === 'offline' ? 'fail' : 'idle'}`}
                                aria-hidden="true"
                              />
                              <strong>{w.name}</strong>
                              <code className="pro-mono">{w.base_url}</code>
                            </div>
                            <div className="pro-meta-row">
                              <span>
                                {w.gpu_name
                                  ? `${w.gpu_name}${w.vram_gb ? ` · ${w.vram_gb} GB VRAM` : ''}`
                                  : w.status}
                              </span>
                              {w.latency_ms != null && <span>{w.latency_ms} ms</span>}
                              {w.last_error && (
                                <span className="pro-text-error">{w.last_error}</span>
                              )}
                            </div>
                          </div>
                          <div className="pro-row-actions">
                            <button
                              type="button"
                              className="pro-btn pro-btn--ghost"
                              onClick={() => void handleProbeWorker(w.id)}
                              disabled={busy}
                            >
                              <ActivityIcon className="size-3.5" aria-hidden="true" />
                              <span>{t('proPage.worker_probe_action')}</span>
                            </button>
                            <button
                              type="button"
                              className="pro-btn pro-btn--ghost"
                              onClick={() => void handleToggleWorker(w)}
                              disabled={busy}
                            >
                              <span>
                                {w.enabled
                                  ? t('proPage.worker_enabled')
                                  : t('proPage.worker_disabled')}
                              </span>
                            </button>
                            <button
                              type="button"
                              className="pro-btn pro-btn--danger"
                              aria-label={t('proPage.delete_action')}
                              onClick={() => void handleDeleteWorker(w.id)}
                              disabled={busy}
                            >
                              <Trash2Icon className="size-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <form className="pro-panel" onSubmit={(e) => void handleDispatchBatch(e)}>
                <h4>{t('proPage.dispatch_title')}</h4>
                <div className="pro-three-col">
                  <label className="pro-field">
                    <span>{t('proPage.project_label')}</span>
                    <input
                      type="text"
                      value={dispatchProject}
                      onChange={(e) => setDispatchProject(e.target.value)}
                    />
                  </label>
                  <label className="pro-field">
                    <span>{t('proPage.voice_label')}</span>
                    <input
                      type="text"
                      value={dispatchVoice}
                      onChange={(e) => setDispatchVoice(e.target.value)}
                    />
                  </label>
                  <label className="pro-field">
                    <span>{t('proPage.rule_select_label')}</span>
                    <select
                      value={dispatchRuleId}
                      onChange={(e) => setDispatchRuleId(e.target.value)}
                    >
                      <option value="">{t('proPage.rule_none_option')}</option>
                      {rules.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name} ({r.naming_template})
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <label className="pro-field">
                  <span>{t('proPage.dispatch_lines_label')}</span>
                  <textarea
                    rows={4}
                    value={dispatchLines}
                    onChange={(e) => setDispatchLines(e.target.value)}
                    placeholder={t('proPage.dispatch_lines_placeholder')}
                  />
                </label>
                <button type="submit" className="pro-btn pro-btn--primary" disabled={busy}>
                  <span>{t('proPage.dispatch_run_action')}</span>
                </button>

                {dispatchResult && (
                  <div className="pro-result-box">
                    <p className="pro-meta-row">
                      <strong>
                        {dispatchResult.succeeded_items}/{dispatchResult.total_items}
                      </strong>
                      <span>{dispatchResult.total_duration_s}s</span>
                    </p>
                    <ul className="pro-list">
                      {dispatchResult.results.map((item) => (
                        <li key={item.index} className="pro-list-item">
                          <div className="pro-list-main">
                            <div className="pro-row-head">
                              <span
                                className={`pro-led pro-led--${item.status === 'succeeded' ? 'ok' : 'fail'}`}
                                aria-hidden="true"
                              />
                              <strong>#{item.index}</strong>
                              <span className="pro-chip">{item.worker_name}</span>
                              {item.audio_filename && (
                                <code className="pro-mono">{item.audio_filename}</code>
                              )}
                            </div>
                            <p className="pro-script-preview">{item.text}</p>
                            {item.error && <p className="pro-text-error">{item.error}</p>}
                          </div>
                          {item.audio_filename && (
                            <audio
                              controls
                              preload="none"
                              className="pro-audio"
                              src={studioAudioUrl(item.audio_filename)}
                            />
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </form>
            </section>
          )}

          {/* ── STATION 2: BATCH AUTOMATION MEMORY ────────────────────────── */}
          {activeTab === 'automation' && (
            <section
              id="pro-panel-automation"
              role="tabpanel"
              aria-labelledby="pro-tab-automation"
              className="pro-station"
            >
              <div className="pro-station-intro">
                <h3>{t('proPage.automation_title')}</h3>
                <p>{t('proPage.automation_body')}</p>
              </div>

              <div className="pro-two-col">
                <form className="pro-panel" onSubmit={(e) => void handleSaveRule(e)}>
                  <h4>{t('proPage.rule_editor_title')}</h4>
                  <label className="pro-field">
                    <span>{t('proPage.rule_name_label')}</span>
                    <input
                      type="text"
                      value={ruleName}
                      onChange={(e) => setRuleName(e.target.value)}
                      placeholder="Episode Naming Standard"
                      required
                    />
                  </label>
                  <div className="pro-two-col-tight">
                    <label className="pro-field">
                      <span>{t('proPage.project_label')}</span>
                      <input
                        type="text"
                        value={ruleProject}
                        onChange={(e) => setRuleProject(e.target.value)}
                      />
                    </label>
                    <label className="pro-field">
                      <span>{t('proPage.subdir_label')}</span>
                      <input
                        type="text"
                        value={ruleSubdir}
                        onChange={(e) => setRuleSubdir(e.target.value)}
                        placeholder="ep01"
                      />
                    </label>
                  </div>
                  <label className="pro-field">
                    <span>{t('proPage.template_label')}</span>
                    <input
                      type="text"
                      value={ruleTemplate}
                      onChange={(e) => setRuleTemplate(e.target.value)}
                    />
                  </label>
                  <div className="pro-two-col-tight">
                    <label className="pro-field">
                      <span>{t('proPage.voice_label')}</span>
                      <input
                        type="text"
                        value={ruleVoice}
                        onChange={(e) => setRuleVoice(e.target.value)}
                      />
                    </label>
                    <label className="pro-field">
                      <span>{t('proPage.language_label')}</span>
                      <input
                        type="text"
                        value={ruleLang}
                        onChange={(e) => setRuleLang(e.target.value)}
                      />
                    </label>
                  </div>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={ruleCommercial}
                      onChange={(e) => setRuleCommercial(e.target.checked)}
                    />
                    <span>{t('proPage.commercial_only_label')}</span>
                  </label>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={ruleAutoPreflight}
                      onChange={(e) => setRuleAutoPreflight(e.target.checked)}
                    />
                    <span>{t('proPage.auto_preflight_label')}</span>
                  </label>
                  <div className="pro-row-actions">
                    <button
                      type="button"
                      className="pro-btn pro-btn--ghost"
                      onClick={() => void handlePreviewRuleNames()}
                    >
                      <span>{t('proPage.preview_names_action')}</span>
                    </button>
                    <button type="submit" className="pro-btn pro-btn--primary" disabled={busy}>
                      <span>{t('proPage.rule_save_action')}</span>
                    </button>
                  </div>
                  {previewNames.length > 0 && (
                    <div className="pro-preview-strip">
                      {previewNames.map((fn) => (
                        <code key={fn} className="pro-mono">
                          {fn}
                        </code>
                      ))}
                    </div>
                  )}
                </form>

                <div className="pro-panel">
                  <h4>{t('proPage.saved_rules_title')}</h4>
                  {rules.length === 0 ? (
                    <p className="pro-empty">{t('proPage.rules_empty')}</p>
                  ) : (
                    <ul className="pro-list">
                      {rules.map((r) => (
                        <li key={r.id} className="pro-list-item">
                          <div className="pro-list-main">
                            <div className="pro-row-head">
                              <strong>{r.name}</strong>
                              <span className="pro-chip">{r.project_name}</span>
                            </div>
                            <code className="pro-mono">{r.naming_template}</code>
                          </div>
                          <div className="pro-row-actions">
                            <button
                              type="button"
                              className="pro-btn pro-btn--ghost"
                              onClick={() => loadRuleIntoForm(r)}
                            >
                              <span>{t('proPage.load_action')}</span>
                            </button>
                            <button
                              type="button"
                              className="pro-btn pro-btn--danger"
                              aria-label={t('proPage.delete_action')}
                              onClick={() => void handleDeleteRule(r.id)}
                            >
                              <Trash2Icon className="size-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <div className="pro-panel">
                <div className="pro-panel-header">
                  <h4>{t('proPage.reports_title')}</h4>
                  <div className="pro-row-actions">
                    <input
                      type="text"
                      className="pro-inline-input"
                      aria-label={t('proPage.report_title_label')}
                      value={reportTitle}
                      onChange={(e) => setReportTitle(e.target.value)}
                    />
                    <button
                      type="button"
                      className="pro-btn pro-btn--primary"
                      onClick={() => void handleGenerateReport()}
                      disabled={busy}
                    >
                      <span>{t('proPage.report_generate_action')}</span>
                    </button>
                  </div>
                </div>
                {reports.length === 0 ? (
                  <p className="pro-empty">{t('proPage.reports_empty')}</p>
                ) : (
                  <ul className="pro-list">
                    {reports.map((rep) => (
                      <li key={rep.id} className="pro-list-item">
                        <div className="pro-list-main">
                          <div className="pro-row-head">
                            <strong>{rep.title}</strong>
                            <span className="pro-chip">{rep.project_name}</span>
                          </div>
                          <div className="pro-meta-row">
                            <span>
                              {rep.succeeded_items}/{rep.total_items} OK
                            </span>
                            <span>{rep.total_duration_s}s</span>
                          </div>
                        </div>
                        <div className="pro-row-actions">
                          <a
                            className="pro-btn pro-btn--ghost"
                            href={batchReportExportUrl(rep.id, 'csv')}
                            download
                          >
                            CSV
                          </a>
                          <a
                            className="pro-btn pro-btn--ghost"
                            href={batchReportExportUrl(rep.id, 'md')}
                            download
                          >
                            MD
                          </a>
                          <a
                            className="pro-btn pro-btn--ghost"
                            href={batchReportExportUrl(rep.id, 'json')}
                            download
                          >
                            JSON
                          </a>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          )}

          {/* ── STATION 3: APPROVED REVISION VAULT ────────────────────────── */}
          {activeTab === 'revisions' && (
            <section
              id="pro-panel-revisions"
              role="tabpanel"
              aria-labelledby="pro-tab-revisions"
              className="pro-station"
            >
              <div className="pro-station-intro">
                <h3>{t('proPage.history_title')}</h3>
                <p>{t('proPage.history_body')}</p>
              </div>

              <div className="pro-two-col">
                <form className="pro-panel" onSubmit={(e) => void handleCreateRevision(e)}>
                  <h4>{t('proPage.revision_snapshot_title')}</h4>
                  <label className="pro-field">
                    <span>{t('proPage.revision_source_take_label')}</span>
                    <select
                      value={revGenId}
                      onChange={(e) => {
                        const gid = e.target.value;
                        setRevGenId(gid);
                        const found = overview?.recent_generations.find((g) => g.id === gid);
                        if (found) {
                          setRevAudioFile(found.audio_path);
                          setRevText(found.text);
                          setRevVoice(found.profile_id ?? 'default');
                        }
                      }}
                    >
                      <option value="">{t('proPage.revision_custom_file_option')}</option>
                      {(overview?.recent_generations ?? []).map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.id} · {g.audio_path} ({g.duration_seconds}s)
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="pro-two-col-tight">
                    <label className="pro-field">
                      <span>{t('proPage.project_label')}</span>
                      <input
                        type="text"
                        value={revProject}
                        onChange={(e) => setRevProject(e.target.value)}
                        required
                      />
                    </label>
                    <label className="pro-field">
                      <span>{t('proPage.item_key_label')}</span>
                      <input
                        type="text"
                        value={revItemKey}
                        onChange={(e) => setRevItemKey(e.target.value)}
                        placeholder="scene01_line01"
                        required
                      />
                    </label>
                  </div>
                  <div className="pro-two-col-tight">
                    <label className="pro-field">
                      <span>{t('proPage.audio_file_label')}</span>
                      <input
                        type="text"
                        value={revAudioFile}
                        onChange={(e) => setRevAudioFile(e.target.value)}
                        placeholder="take.wav"
                      />
                    </label>
                    <label className="pro-field">
                      <span>{t('proPage.model_tag_label')}</span>
                      <input
                        type="text"
                        value={revModel}
                        onChange={(e) => setRevModel(e.target.value)}
                        placeholder="kokoro-82m"
                      />
                    </label>
                  </div>
                  <label className="pro-field">
                    <span>{t('proPage.script_text_label')}</span>
                    <textarea
                      rows={2}
                      value={revText}
                      onChange={(e) => setRevText(e.target.value)}
                    />
                  </label>
                  <label className="pro-field">
                    <span>{t('proPage.notes_label')}</span>
                    <input
                      type="text"
                      value={revNotes}
                      onChange={(e) => setRevNotes(e.target.value)}
                      placeholder="Director approved pacing"
                    />
                  </label>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={revApproved}
                      onChange={(e) => setRevApproved(e.target.checked)}
                    />
                    <span>{t('proPage.mark_approved_label')}</span>
                  </label>
                  <button type="submit" className="pro-btn pro-btn--primary" disabled={busy}>
                    <span>{t('proPage.revision_save_action')}</span>
                  </button>
                </form>

                <div className="pro-panel">
                  <h4>{t('proPage.ab_compare_title')}</h4>
                  <div className="pro-two-col-tight">
                    <label className="pro-field">
                      <span>Take A</span>
                      <select
                        value={compareLeftId}
                        onChange={(e) => setCompareLeftId(e.target.value)}
                      >
                        <option value="">--</option>
                        {revisions.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.item_key} v{r.version_num} ({r.duration_seconds}s)
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="pro-field">
                      <span>Take B</span>
                      <select
                        value={compareRightId}
                        onChange={(e) => setCompareRightId(e.target.value)}
                      >
                        <option value="">--</option>
                        {revisions.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.item_key} v{r.version_num} ({r.duration_seconds}s)
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <button
                    type="button"
                    className="pro-btn pro-btn--ghost"
                    onClick={() => void handleCompareRevisions()}
                    disabled={busy || !compareLeftId || !compareRightId}
                  >
                    <GitCompareArrowsIcon className="size-3.5" aria-hidden="true" />
                    <span>{t('proPage.ab_compare_action')}</span>
                  </button>

                  {compareData && (
                    <div className="pro-result-box">
                      <div className="pro-meta-row">
                        <span>
                          WER: <strong>{(compareData.text_drift_wer * 100).toFixed(1)}%</strong>
                        </span>
                        <span>
                          Δt: <strong>{compareData.duration_delta_seconds}s</strong>
                        </span>
                        <span>
                          SHA-256:{' '}
                          <strong>
                            {compareData.identical_audio
                              ? t('proPage.ab_identical')
                              : t('proPage.ab_modified')}
                          </strong>
                        </span>
                      </div>
                      <div className="pro-ab-players">
                        <div>
                          <span className="pro-chip">
                            A · v{compareData.left.version_num}
                          </span>
                          <audio
                            controls
                            preload="none"
                            className="pro-audio"
                            src={studioAudioUrl(compareData.left.audio_filename)}
                          />
                        </div>
                        <div>
                          <span className="pro-chip">
                            B · v{compareData.right.version_num}
                          </span>
                          <audio
                            controls
                            preload="none"
                            className="pro-audio"
                            src={studioAudioUrl(compareData.right.audio_filename)}
                          />
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <div className="pro-panel">
                <div className="pro-panel-header">
                  <h4>{t('proPage.revision_vault_title')}</h4>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={filterApprovedOnly}
                      onChange={(e) => setFilterApprovedOnly(e.target.checked)}
                    />
                    <span>{t('proPage.approved_only_filter')}</span>
                  </label>
                </div>
                {revisions.length === 0 ? (
                  <p className="pro-empty">{t('proPage.revisions_empty')}</p>
                ) : (
                  <ul className="pro-list">
                    {revisions.map((rev) => (
                      <li key={rev.id} className="pro-list-item">
                        <div className="pro-list-main">
                          <div className="pro-row-head">
                            <span
                              className={`pro-led pro-led--${rev.approved ? 'ok' : 'idle'}`}
                              aria-hidden="true"
                            />
                            <strong>
                              {rev.project_name} / {rev.item_key} · v{rev.version_num}
                            </strong>
                            <code className="pro-mono">{rev.sha256.slice(0, 10)}</code>
                            <span>
                              {rev.duration_seconds}s · {rev.sample_rate} Hz
                            </span>
                          </div>
                          {rev.text && <p className="pro-script-preview">{rev.text}</p>}
                          {rev.notes && <p className="pro-note-line">{rev.notes}</p>}
                        </div>
                        <div className="pro-row-actions">
                          <audio
                            controls
                            preload="none"
                            className="pro-audio"
                            src={studioAudioUrl(rev.audio_filename)}
                          />
                          <button
                            type="button"
                            className="pro-btn pro-btn--ghost"
                            onClick={() => void handleToggleApproved(rev)}
                          >
                            <span>
                              {rev.approved
                                ? t('proPage.status_approved')
                                : t('proPage.status_draft')}
                            </span>
                          </button>
                          <button
                            type="button"
                            className="pro-btn pro-btn--ghost"
                            onClick={() => void handleRestoreRevision(rev.id)}
                          >
                            <RotateCcwIcon className="size-3.5" aria-hidden="true" />
                            <span>{t('proPage.restore_action')}</span>
                          </button>
                          <button
                            type="button"
                            className="pro-btn pro-btn--danger"
                            aria-label={t('proPage.delete_action')}
                            onClick={() => void handleDeleteRevision(rev.id)}
                          >
                            <Trash2Icon className="size-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          )}

          {/* ── STATION 4: PROJECT PREFLIGHT QC ───────────────────────────── */}
          {activeTab === 'preflight' && (
            <section
              id="pro-panel-preflight"
              role="tabpanel"
              aria-labelledby="pro-tab-preflight"
              className="pro-station"
            >
              <div className="pro-station-intro">
                <h3>{t('proPage.preflight_title')}</h3>
                <p>{t('proPage.preflight_body')}</p>
              </div>

              <form className="pro-panel" onSubmit={(e) => void handleRunPreflight(e)}>
                <div className="pro-two-col-tight">
                  <label className="pro-field">
                    <span>{t('proPage.project_label')}</span>
                    <input
                      type="text"
                      value={pfProject}
                      onChange={(e) => setPfProject(e.target.value)}
                    />
                  </label>
                  <label className="pro-field">
                    <span>{t('proPage.template_label')}</span>
                    <input
                      type="text"
                      value={pfTemplate}
                      onChange={(e) => setPfTemplate(e.target.value)}
                    />
                  </label>
                </div>
                <div className="pro-row-actions">
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={pfApprovedOnly}
                      onChange={(e) => setPfApprovedOnly(e.target.checked)}
                    />
                    <span>{t('proPage.approved_only_filter')}</span>
                  </label>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={pfCommercial}
                      onChange={(e) => setPfCommercial(e.target.checked)}
                    />
                    <span>{t('proPage.commercial_only_label')}</span>
                  </label>
                  <button type="submit" className="pro-btn pro-btn--primary" disabled={busy}>
                    <ShieldCheckIcon className="size-3.5" aria-hidden="true" />
                    <span>{t('proPage.preflight_run_action')}</span>
                  </button>
                </div>
                <p className="pro-footnote">{t('proPage.commercial_body')}</p>
              </form>

              {preflightResult && (
                <div className="pro-panel">
                  <div className="pro-panel-header">
                    <div className="pro-row-head">
                      <span
                        className={`pro-led pro-led--${preflightResult.ready ? 'ok' : 'fail'}`}
                        aria-hidden="true"
                      />
                      <h4>
                        {preflightResult.ready
                          ? t('proPage.preflight_ready')
                          : t('proPage.preflight_blocked')}
                      </h4>
                    </div>
                    <strong className="pro-score-badge">{preflightResult.score}%</strong>
                  </div>

                  <ul className="pro-list">
                    {preflightResult.checks.map((chk) => (
                      <li key={chk.id} className="pro-list-item">
                        <div className="pro-list-main">
                          <div className="pro-row-head">
                            {chk.status === 'pass' ? (
                              <CheckCircle2Icon
                                className="size-4 pro-icon-ok"
                                aria-hidden="true"
                              />
                            ) : chk.status === 'warn' ? (
                              <TriangleAlertIcon
                                className="size-4 pro-icon-warn"
                                aria-hidden="true"
                              />
                            ) : (
                              <XCircleIcon className="size-4 pro-icon-fail" aria-hidden="true" />
                            )}
                            <strong>{chk.label}</strong>
                          </div>
                          <p className="pro-note-line">{chk.detail}</p>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {/* ── STATION 5: COMPLETE DELIVERY PACKAGER ─────────────────────── */}
          {activeTab === 'delivery' && (
            <section
              id="pro-panel-delivery"
              role="tabpanel"
              aria-labelledby="pro-tab-delivery"
              className="pro-station"
            >
              <div className="pro-station-intro">
                <h3>{t('proPage.delivery_title')}</h3>
                <p>{t('proPage.delivery_body')}</p>
              </div>

              <div className="pro-two-col">
                <form className="pro-panel" onSubmit={(e) => void handleBuildDelivery(e)}>
                  <h4>{t('proPage.delivery_builder_title')}</h4>
                  <label className="pro-field">
                    <span>{t('proPage.delivery_name_label')}</span>
                    <input
                      type="text"
                      value={pkgName}
                      onChange={(e) => setPkgName(e.target.value)}
                      required
                    />
                  </label>
                  <div className="pro-two-col-tight">
                    <label className="pro-field">
                      <span>{t('proPage.project_label')}</span>
                      <input
                        type="text"
                        value={pkgProject}
                        onChange={(e) => setPkgProject(e.target.value)}
                      />
                    </label>
                    <label className="pro-field">
                      <span>{t('proPage.template_label')}</span>
                      <input
                        type="text"
                        value={pkgTemplate}
                        onChange={(e) => setPkgTemplate(e.target.value)}
                      />
                    </label>
                  </div>
                  <label className="pro-field">
                    <span>{t('proPage.notes_label')}</span>
                    <textarea
                      rows={3}
                      value={pkgNotes}
                      onChange={(e) => setPkgNotes(e.target.value)}
                      placeholder="Client handoff notes, Loudness target -16 LUFS"
                    />
                  </label>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={pkgApprovedOnly}
                      onChange={(e) => setPkgApprovedOnly(e.target.checked)}
                    />
                    <span>{t('proPage.approved_only_filter')}</span>
                  </label>
                  <label className="pro-check">
                    <input
                      type="checkbox"
                      checked={pkgCaptions}
                      onChange={(e) => setPkgCaptions(e.target.checked)}
                    />
                    <span>{t('proPage.include_captions_label')}</span>
                  </label>
                  <button type="submit" className="pro-btn pro-btn--primary" disabled={busy}>
                    <PackageCheckIcon className="size-3.5" aria-hidden="true" />
                    <span>{t('proPage.delivery_build_action')}</span>
                  </button>
                </form>

                <div className="pro-panel">
                  <h4>{t('proPage.deliveries_archive_title')}</h4>
                  {deliveries.length === 0 ? (
                    <p className="pro-empty">{t('proPage.deliveries_empty')}</p>
                  ) : (
                    <ul className="pro-list">
                      {deliveries.map((d) => (
                        <li key={d.id} className="pro-list-item">
                          <div className="pro-list-main">
                            <div className="pro-row-head">
                              <strong>{d.name}</strong>
                              <span className="pro-chip">{d.project_name}</span>
                            </div>
                            <div className="pro-meta-row">
                              <span>{d.item_count} WAV</span>
                              <span>{d.total_duration_s}s</span>
                              <span>{formatBytes(d.total_bytes)}</span>
                            </div>
                            <code className="pro-mono">{d.zip_filename}</code>
                          </div>
                          <div className="pro-row-actions">
                            <a
                              className="pro-btn pro-btn--primary"
                              href={deliveryDownloadUrl(d.id)}
                              download
                            >
                              <DownloadIcon className="size-3.5" aria-hidden="true" />
                              <span>ZIP</span>
                            </a>
                            <button
                              type="button"
                              className="pro-btn pro-btn--danger"
                              aria-label={t('proPage.delete_action')}
                              onClick={() => void handleDeleteDelivery(d.id)}
                            >
                              <Trash2Icon className="size-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </section>
          )}

          <footer className="pro-console-footer">
            <strong>{t('proPage.free_forever')}</strong>
            <span>{t('proPage.free_body')}</span>
            <span>· {t('proPage.free_note')}</span>
          </footer>
        </div>
      </div>
    </div>
  );
}
