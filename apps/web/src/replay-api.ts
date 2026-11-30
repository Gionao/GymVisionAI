import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';

export interface ReplayRun { id: string; job_id: string; created_at: string; model: string | null; version: string | null }
export interface Point {
  group: string; index: number; name: string; state: string; x: number | null; y: number | null;
  smoothed_x: number | null; smoothed_y: number | null; visibility: number | null;
}
export interface PoseFrame {
  frame_index: number; landmarks: Point[]; track_state: string; track_event: string; track_id: string | null;
  bbox: {left: number; top: number; right: number; bottom: number} | null;
  quality: {code: string; provenance: string; value: number | null}[];
}
export interface Replay {
  video_id: string;
  annotated_artifact: string;
  clean_artifact: string | null;
  average_rate: string | null;
  markers: {index: number; kind: 'quality' | 'tracking'; code: string}[];
  markers_truncated: boolean;
  timing: [string, string][];
  mapping: { proxy_time_base: string; proxy_width: number; proxy_height: number; oriented_width: number; oriented_height: number; rotation_ccw: number; source_origin: string };
  topology: { group: string; connections: [number, number][] }[];
}

export const replayPath = (run: ReplayRun) => `/api/v1/analyses/${run.job_id}/runs/${run.id}`;
export const artifactUrl = (run: ReplayRun, artifact: string) =>
  `/api/v1/analyses/${run.job_id}/artifacts/${artifact}?inline=true`;

@Injectable({ providedIn: 'root' })
export class ReplayApi {
  private readonly http = inject(HttpClient);
  runs(videoId: string) { return this.http.get<ReplayRun[]>(`/api/v1/videos/${encodeURIComponent(videoId)}/replays`); }
  index(run: ReplayRun) { return this.http.get<Replay>(replayPath(run) + '/replay', { timeout: 35000 }); }
  frames(run: ReplayRun, start: number, includeFace: boolean) {
    return this.http.get<PoseFrame[]>(replayPath(run) + '/replay/frames', { params: { start, include_face: includeFace }, timeout: 35000 });
  }
}
