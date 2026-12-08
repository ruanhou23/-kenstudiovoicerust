import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const apiMocks = vi.hoisted(() => ({
  fetchProOverview: vi.fn(),
  fetchWorkers: vi.fn(),
  createWorker: vi.fn(),
  patchWorker: vi.fn(),
  deleteWorker: vi.fn(),
  probeWorker: vi.fn(),
  dispatchRemoteTts: vi.fn(),
  fetchBatchRules: vi.fn(),
  saveBatchRule: vi.fn(),
  deleteBatchRule: vi.fn(),
  previewBatchNames: vi.fn(),
  fetchBatchReports: vi.fn(),
  generateBatchReport: vi.fn(),
  batchReportExportUrl: vi.fn((id: string, fmt: string) => `/api/pro/batch-reports/${id}/export?fmt=${fmt}`),
  fetchRevisions: vi.fn(),
  createRevision: vi.fn(),
  patchRevision: vi.fn(),
  deleteRevision: vi.fn(),
  compareRevisions: vi.fn(),
  restoreRevision: vi.fn(),
  runPreflight: vi.fn(),
  fetchDeliveries: vi.fn(),
  createDelivery: vi.fn(),
  deliveryDownloadUrl: vi.fn((id: string) => `/api/pro/deliveries/${id}/download`),
  deleteDelivery: vi.fn(),
  studioAudioUrl: vi.fn((name: string) => `/api/audio/${name}`),
}));

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock('@/components/app-shell/workspace-header', () => ({
  WorkspaceHeader: ({ children }: { children: React.ReactNode }) => <header>{children}</header>,
}));

vi.mock('./pro-api', () => apiMocks);

import { ProPage } from './pro-page';

beforeEach(() => {
  apiMocks.fetchProOverview.mockResolvedValue({
    workers_total: 1,
    workers_online: 1,
    batch_rules: 1,
    batch_reports: 0,
    revisions_total: 2,
    revisions_approved: 1,
    deliveries_total: 0,
    recent_generations: [],
  });
  apiMocks.fetchWorkers.mockResolvedValue([
    {
      id: 'w1',
      name: 'RTX-4090-Node',
      base_url: 'http://192.168.1.50:8000',
      has_token: false,
      enabled: true,
      status: 'online',
      gpu_name: 'NVIDIA RTX 4090',
      vram_gb: 24,
      latency_ms: 4.2,
      last_error: '',
      last_checked_at: 1700000000,
      created_at: 1700000000,
    },
  ]);
  apiMocks.fetchBatchRules.mockResolvedValue([
    {
      id: 'r1',
      name: 'Episode Standard',
      project_name: 'studio',
      output_subdir: '',
      naming_template: '{project}_{index:03d}_{voice}.wav',
      default_voice: 'default',
      default_language: 'Auto',
      commercial_only: false,
      auto_preflight: true,
      created_at: 1700000000,
      updated_at: 1700000000,
    },
  ]);
  apiMocks.fetchBatchReports.mockResolvedValue([]);
  apiMocks.fetchRevisions.mockResolvedValue([]);
  apiMocks.fetchDeliveries.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

it('renders the unlocked 5-station Pro Studio console without external pricing or licence prompts', async () => {
  render(<ProPage />);
  await waitFor(() => expect(screen.getByText('RTX-4090-Node')).toBeVisible());

  expect(screen.getByRole('heading', { level: 1, name: 'proPage.title' })).toBeVisible();
  expect(screen.getByText('proPage.local_studio_badge')).toBeVisible();
  expect(screen.getByRole('tab', { name: 'proPage.tab_workers' })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  expect(screen.getByRole('tab', { name: 'proPage.tab_automation' })).toBeVisible();
  expect(screen.getByRole('tab', { name: 'proPage.tab_revisions' })).toBeVisible();
  expect(screen.getByRole('tab', { name: 'proPage.tab_preflight' })).toBeVisible();
  expect(screen.getByRole('tab', { name: 'proPage.tab_delivery' })).toBeVisible();

  // No checkout links or licence key activation gates
  expect(screen.queryByText('$99')).not.toBeInTheDocument();
  expect(screen.queryByText('$199')).not.toBeInTheDocument();
});

it('registers and probes a remote GPU worker', async () => {
  apiMocks.createWorker.mockResolvedValue({
    id: 'w2',
    name: 'Studio-A100',
    base_url: 'http://10.0.0.8:8000',
    has_token: false,
    enabled: true,
    status: 'unknown',
    gpu_name: '',
    vram_gb: 0,
    latency_ms: null,
    last_error: '',
    last_checked_at: null,
    created_at: 1700000100,
  });
  apiMocks.probeWorker.mockResolvedValue({
    id: 'w1',
    name: 'RTX-4090-Node',
    base_url: 'http://192.168.1.50:8000',
    has_token: false,
    enabled: true,
    status: 'online',
    gpu_name: 'NVIDIA RTX 4090',
    vram_gb: 24,
    latency_ms: 3.1,
    last_error: '',
    last_checked_at: 1700000200,
    created_at: 1700000000,
  });

  render(<ProPage />);
  await waitFor(() => expect(screen.getByText('RTX-4090-Node')).toBeVisible());

  fireEvent.click(screen.getByRole('button', { name: 'proPage.worker_probe_action' }));
  await waitFor(() => expect(apiMocks.probeWorker).toHaveBeenCalledWith('w1'));

  fireEvent.change(screen.getByPlaceholderText('RTX-4090-LAN'), {
    target: { value: 'Studio-A100' },
  });
  fireEvent.change(screen.getByPlaceholderText('http://192.168.1.50:8000'), {
    target: { value: 'http://10.0.0.8:8000' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'proPage.worker_add_action' }));
  await waitFor(() =>
    expect(apiMocks.createWorker).toHaveBeenCalledWith({
      name: 'Studio-A100',
      base_url: 'http://10.0.0.8:8000',
      api_token: '',
      enabled: true,
    }),
  );
});

it('switches across Batch Memory, Preflight QC, and Delivery Packager stations', async () => {
  apiMocks.previewBatchNames.mockResolvedValue(['studio_001_default.wav', 'studio_002_default.wav']);
  apiMocks.runPreflight.mockResolvedValue({
    ready: true,
    score: 100,
    project_name: 'studio',
    item_count: 2,
    checks: [
      {
        id: 'audio_integrity',
        label: 'Audio files present and readable WAV',
        status: 'pass',
        detail: 'All 2 WAV file(s) verified on disk.',
      },
    ],
  });
  apiMocks.createDelivery.mockResolvedValue({
    id: 'd1',
    name: 'Master_Delivery_v1',
    project_name: 'studio',
    zip_filename: 'Master_Delivery_v1_d1.zip',
    item_count: 2,
    total_bytes: 40960,
    total_duration_s: 3.4,
    notes: '',
    created_at: 1700000500,
  });

  render(<ProPage />);
  await waitFor(() => expect(screen.getByText('RTX-4090-Node')).toBeVisible());

  // Station 2: Batch Memory
  fireEvent.click(screen.getByRole('tab', { name: 'proPage.tab_automation' }));
  await waitFor(() => expect(screen.getByText('Episode Standard')).toBeVisible());
  fireEvent.click(screen.getByRole('button', { name: 'proPage.preview_names_action' }));
  await waitFor(() => expect(screen.getByText('studio_001_default.wav')).toBeVisible());

  // Station 4: Preflight QC
  fireEvent.click(screen.getByRole('tab', { name: 'proPage.tab_preflight' }));
  fireEvent.click(screen.getByRole('button', { name: 'proPage.preflight_run_action' }));
  await waitFor(() => expect(screen.getByText('100%')).toBeVisible());
  expect(screen.getByText('proPage.preflight_ready')).toBeVisible();

  // Station 5: Delivery Packager
  fireEvent.click(screen.getByRole('tab', { name: 'proPage.tab_delivery' }));
  fireEvent.click(screen.getByRole('button', { name: 'proPage.delivery_build_action' }));
  await waitFor(() => expect(apiMocks.createDelivery).toHaveBeenCalled());
});
