import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';

export interface DatasetEntry {
  video_id: string; discipline: string; apparatus: string; element: string; level: string | null;
  view: string; camera: string | null; light: string; quality: string; occlusion: string;
  origin: string; session_code: string | null; gym_code: string | null; training_authorization_ref: string | null;
}
export interface DatasetVersion {
  id: string; name: string; version: number; sha256: string; entries: number;
  revoked_at: string | null; deletion_confirmed_at: string | null;
}
export interface FixtureResult {
  mean_ms: number; p50_ms: number; p95_ms: number; inference_fps: number;
  diagnostics: { core_available: number; core_missing: number; feet_available: number;
    additional_coverage: Partial<Record<string, number>>; accuracy: { pck: number; pck_threshold: number } | null };
}
export interface Experiment {
  schema_version: number; experiment: string; warmup_per_fixture: number; iterations_per_fixture: number;
  model: {model_id: string; version: string; profile: string; effective_device: string; runtime: string};
  model_sha256: string;
  fixtures: Record<string, FixtureResult>;
  video: { frames: number; seconds: number; fps: number; missing_decoded_frames: number; camera_drop: number | null };
  resources: {provider: string; duration_seconds: number; max_sampled_rss_bytes: number;
    process_cpu_percent_one_core: number; vram_bytes: number | null; gpu_utilization: number | null; energy_joules: number | null};
}

@Injectable({ providedIn: 'root' })
export class ResearchApi {
  private readonly http = inject(HttpClient);
  versions() { return this.http.get<DatasetVersion[]>('/api/v1/datasets'); }
  create(name: string, entries: DatasetEntry[]) { return this.http.post<DatasetVersion>('/api/v1/datasets', { name, entries }); }
  revoke(id: string) { return this.http.post<DatasetVersion>(`/api/v1/datasets/${id}/revoke`, null); }
  revokeTraining(reference: string) {
    return this.http.post<{affected_versions: DatasetVersion[]}>(`/api/v1/datasets/training-authorizations/${encodeURIComponent(reference)}/revoke`, null);
  }
  confirmDeletion(id: string) {
    return this.http.post<DatasetVersion>(`/api/v1/datasets/${id}/deletion`, { confirmation: 'copies_verified' });
  }
  experiments() { return this.http.get<Experiment[]>('/api/v1/experiments'); }
}
