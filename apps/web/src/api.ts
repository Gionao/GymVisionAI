import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';

export type JobState = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled' | 'interrupted';
export type Profile = 'body' | 'wholebody' | 'high_detail';
export interface Athlete { id: string; pseudonym: string }
export interface Camera { id: string; label: string; kind: string; enabled: boolean }
export interface Model { id: string; version: string | null; profiles?: Profile[]; backend: string; status: string }
export interface Job { id: string; video_id: string; state: JobState; cancel_requested: boolean; created_at: string }
export interface Video { id: string; athlete_id: string; size_bytes: number; created_at: string }
export interface Capture { id: string; camera_id: string; athlete_id: string; created_at: string; ended_at: string | null }
export interface Run { id: string; state: JobState; configuration: { model_id?: string; apparatus?: string | null }; runtime: Record<string, unknown> | null; duration_ms: number | null; error_code: string | null }
export interface Result { job: Job; run: Run | null; artifacts: { id: string; kind: string }[] }
export interface Diagnostics { database: string; verified_pose_device: 'cpu'; pose_interpreter_present: boolean; max_upload_bytes: number }
export interface Consumer { state: string; completed: number; skipped: number; latency_ns: number | null }
export interface LiveStatus { source_id: string | null; state: string; observed_fps: number | null; source_dropped: number | null; consumers: Partial<Record<'pose' | 'record', Consumer>> }
export interface SourceSelection { source: string; index: number; width: number; height: number; fps: number; camera_id: string | null; athlete_id: string | null }

const captureTimeout = 4000;

@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);
  health() { return this.http.get<{ status: string; database: string }>('/api/v1/health'); }
  diagnostics() { return this.http.get<Diagnostics>('/api/v1/diagnostics'); }
  models() { return this.http.get<Model[]>('/api/v1/models'); }
  athletes() { return this.http.get<Athlete[]>('/api/v1/athletes'); }
  cameras() { return this.http.get<Camera[]>('/api/v1/cameras'); }
  videos() { return this.http.get<Video[]>('/api/v1/videos'); }
  sessions() { return this.http.get<Capture[]>('/api/v1/capture-sessions'); }
  jobs() { return this.http.get<Job[]>('/api/v1/analyses'); }
  job(id: string) { return this.http.get<Job>(`/api/v1/analyses/${id}`); }
  result(id: string) { return this.http.get<Result>(`/api/v1/analyses/${id}/results`); }
  upload(athleteId: string, file: File) {
    return this.http.post<Video>('/api/v1/videos', file, {
      params: { athlete_id: athleteId, filename: file.name },
      headers: { 'Content-Type': 'application/octet-stream' },
      observe: 'events', reportProgress: true,
    });
  }
  analyze(videoId: string, modelId: string, profile: Profile, apparatus: string | null, key: string) {
    return this.http.post<Job>('/api/v1/analyses', {
      video_id: videoId, model_id: modelId, profile, apparatus, requested_device: 'cpu',
    }, { headers: { 'Idempotency-Key': key } });
  }
  cancel(id: string) { return this.http.post<Job>(`/api/v1/analyses/${id}/cancel`, null); }
  liveStatus() { return this.http.get<LiveStatus>('/capture-control/status', { timeout: captureTimeout }); }
  sources() { return this.http.get<{ sources: string[]; mobile: boolean }>('/capture-control/sources', { timeout: captureTimeout }); }
  devices() { return this.http.get<{ index: number }[]>('/capture-control/devices'); }
  selectSource(selection: SourceSelection) { return this.http.post<{ source_id: string }>('/capture-control/source', selection); }
  pair(selection: SourceSelection) { return this.http.post<{ url: string; expires_in_seconds: number }>('/capture-control/pair', selection); }
  qr(url: string) { return this.http.post('/capture-control/qr', { url }, { responseType: 'blob' }); }
  frame(kind: 'preview' | 'overlay') { return this.http.get(`/capture-control/${kind}`, { params: kind === 'preview' ? { raw: 'true' } : {}, responseType: 'blob', timeout: captureTimeout }); }
  liveCommand(command: 'record' | 'infer' | 'stop' | 'revoke' | 'consumers/record/stop' | 'consumers/pose/stop') {
    return this.http.post<unknown>(`/capture-control/${command}`, command === 'infer' ? {} : null);
  }
}
