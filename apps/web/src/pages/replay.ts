import { AfterViewInit, Component, DestroyRef, ElementRef, ViewChild, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { Subscription, catchError, distinctUntilChanged, map, of, switchMap } from 'rxjs';
import { PoseFrame, Replay, ReplayApi, ReplayRun, artifactUrl, replayPath } from '../replay-api';
import { Layer, defaults, drawPose, layers } from '../replay-overlay';
import { frameAt, rational } from '../replay-timing';
import { problem } from '../state';
import { Status } from '../status';

type Mode = 'clean' | 'annotated' | 'compare' | 'original';
type Marker = {index: number; label: string};
const pageSize = 32;

@Component({
  imports: [RouterLink, Status],
  templateUrl: './replay.html',
  styleUrl: './replay.css',
})
export class ReplayPage implements AfterViewInit {
  @ViewChild('primary', { static: true }) primary!: ElementRef<HTMLVideoElement>;
  @ViewChild('secondary', { static: true }) secondary!: ElementRef<HTMLVideoElement>;
  @ViewChild('canvas', { static: true }) canvas!: ElementRef<HTMLCanvasElement>;

  private readonly route = inject(ActivatedRoute);
  private readonly api = inject(ReplayApi);
  private readonly destroy = inject(DestroyRef);
  private readonly pages = new Map<number, PoseFrame[]>();
  private readonly pendingPages = new Map<number, Subscription>();
  private request?: Subscription;
  private callback?: number;
  private indexTimes: number[] = [];
  private resize?: ResizeObserver;
  private resumeAt = 0;
  private loadedStill: string | null = null;

  readonly loading = signal(true);
  readonly error = signal('');
  readonly run = signal<ReplayRun | null>(null);
  readonly replay = signal<Replay | null>(null);
  readonly runs = signal<ReplayRun[]>([]);
  readonly index = signal(0);
  readonly frame = signal<PoseFrame | undefined>(undefined);
  readonly mode = signal<Mode>('clean');
  readonly playback = signal(false);
  readonly snapshot = signal<number | null>(null);
  readonly rate = signal(1);
  readonly zoom = signal(1);
  readonly panX = signal(0);
  readonly panY = signal(0);
  readonly markers = signal<Marker[]>([]);
  readonly faces = signal(false);
  readonly layers = Object.entries(layers) as [Layer, string][];
  readonly options = signal({ ...defaults });
  readonly formatOptions = [
    ['mp4', 'MP4 annotato'], ['json', 'JSON landmark'], ['csv', 'CSV landmark'],
    ['parquet', 'Parquet'], ['report', 'Rapporto JSON'], ['text', 'Rapporto leggibile'],
  ];
  readonly exports = signal(['mp4', 'json', 'report']);

  ngAfterViewInit() {
    const video = this.primary.nativeElement;
    this.resize = new ResizeObserver(() => this.draw());
    this.resize.observe(this.canvas.nativeElement);
    if ('requestVideoFrameCallback' in video) this.scheduleFrame();
    this.destroy.onDestroy(() => {
      if (this.callback !== undefined) video.cancelVideoFrameCallback(this.callback);
      this.resize?.disconnect();
      this.resetPages();
    });
    this.route.paramMap.pipe(map(params => params.get('video') ?? ''), distinctUntilChanged(),
      switchMap(id => {
        this.request?.unsubscribe();
        video.pause();
        this.resetPages();
        this.replay.set(null);
        this.run.set(null);
        this.runs.set([]);
        this.loading.set(true);
        this.error.set('');
        return this.api.runs(id).pipe(catchError(error => {
          this.error.set(problem(error));
          return of([]);
        }));
      }), takeUntilDestroyed(this.destroy)).subscribe(items => {
      this.runs.set(items);
      const wanted = this.route.snapshot.queryParamMap.get('run');
      const first = items.find(item => item.id === wanted) ?? items[0];
      if (first) this.choose(first.id);
      else this.loading.set(false);
    });
  }

  choose(id: string) {
    const run = this.runs().find(item => item.id === id);
    if (!run) return;
    this.request?.unsubscribe();
    this.primary.nativeElement.pause();
    this.resetPages();
    this.loadedStill = null;
    this.faces.set(false);
    this.options.set({ ...defaults });
    this.run.set(run);
    this.replay.set(null);
    this.markers.set([]);
    this.snapshot.set(null);
    this.index.set(0);
    this.resumeAt = 0;
    this.loading.set(true);
    this.error.set('');
    this.request = this.api.index(run).pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: replay => {
        this.indexTimes = replay.timing.map(([pts]) => Number(pts) * rational(replay.mapping.proxy_time_base));
        this.mode.set(replay.clean_artifact ? 'clean' : 'annotated');
        this.replay.set(replay);
        this.loadFrame(0);
        this.loading.set(false);
      },
      error: error => { this.error.set(problem(error)); this.loading.set(false); },
    });
  }

  setMode(mode: Mode) {
    if (this.mode() === mode) return;
    this.primary.nativeElement.pause();
    this.resumeAt = this.index();
    this.mode.set(mode);
    this.snapshot.set(null);
    this.draw();
  }

  mediaUrl(secondary = false) {
    const run = this.run();
    const replay = this.replay();
    if (!run || !replay) return null;
    if (secondary || this.mode() === 'annotated') return artifactUrl(run, replay.annotated_artifact);
    if (this.mode() === 'original' || !replay.clean_artifact) return `/api/v1/videos/${replay.video_id}/download?inline=true`;
    return artifactUrl(run, replay.clean_artifact);
  }

  stillUrl(secondary = false) {
    const run = this.run();
    const index = this.snapshot();
    if (!run || index === null) return null;
    const view = secondary || this.mode() === 'annotated' ? 'annotated'
      : this.mode() === 'original' || !this.replay()?.clean_artifact ? 'original' : 'clean';
    return replayPath(run) + `/replay/frame/${index}?view=${view}`;
  }

  stillReady(url: string) {
    this.loadedStill = url;
    this.draw();
  }

  mediaReady() {
    const video = this.primary.nativeElement;
    video.playbackRate = this.rate();
    if (this.resumeAt && this.mode() !== 'original') this.seek(this.resumeAt, false);
    this.resumeAt = 0;
  }

  async togglePlay() {
    const video = this.primary.nativeElement;
    if (!video.paused) {
      video.pause();
      return;
    }
    if (this.snapshot() !== null) this.seek(this.index(), false);
    try { await video.play(); } catch { this.mediaError(); }
  }

  onPlay(playing: boolean) {
    this.playback.set(playing);
    const second = this.secondary.nativeElement;
    if (!playing) second.pause();
    else if (this.mode() === 'compare') {
      const video = this.primary.nativeElement;
      second.currentTime = video.currentTime;
      void second.play().catch(() => this.mediaError());
    }
  }

  seek(index: number, exact: boolean) {
    const video = this.primary.nativeElement;
    if (!this.indexTimes.length) return;
    index = Math.max(0, Math.min(this.indexTimes.length - 1, index));
    if (exact) video.pause();
    if (this.mode() !== 'original' && video.readyState) video.currentTime = this.indexTimes[index];
    const second = this.secondary.nativeElement;
    if (this.mode() === 'compare' && second.readyState) second.currentTime = this.indexTimes[index];
    this.snapshot.set(exact ? index : null);
    this.loadFrame(index);
  }

  changeRate(value: number) {
    this.rate.set(value);
    this.primary.nativeElement.playbackRate = value;
    this.secondary.nativeElement.playbackRate = value;
  }

  fps(value: string) {
    return new Intl.NumberFormat('it-IT', { maximumFractionDigits: 2 }).format(rational(value));
  }

  tracking(state: string) {
    const labels: Record<string, string> = { waiting: 'in attesa', tracking: 'attivo', lost: 'perso', suspended: 'sospeso' };
    return labels[state] ?? state;
  }

  quality(code: string) {
    const labels: Record<string, string> = {
      laplacian_variance: 'Varianza del Laplaciano', possible_blur: 'Possibile sfocatura',
      skeleton_unavailable: 'Scheletro non disponibile', possible_occlusion: 'Possibile occlusione',
      low_native_score: 'Confidenza nativa bassa', landmarks_outside_frame: 'Landmark fuori campo',
      possible_clipping: 'Possibile ritaglio', possible_jitter: 'Possibile instabilità',
      possible_left_right_swap: 'Possibile inversione destra/sinistra',
      tracking_multiple_candidates: 'Più candidati', tracking_identity_ambiguous: 'Identità incerta',
    };
    return labels[code] ?? code;
  }

  sourceTime() {
    const replay = this.replay();
    return replay ? ((this.indexTimes[this.index()] ?? 0) + rational(replay.mapping.source_origin)).toFixed(6) : '–';
  }

  async fullscreen(element: HTMLElement) {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await element.requestFullscreen();
    } catch { this.error.set('Schermo intero non disponibile in questo browser.'); }
  }

  toggleLayer(layer: Layer, enabled: boolean) {
    this.options.update(options => ({ ...options, [layer]: enabled }));
    if (layer === 'face') {
      this.resetPages();
      this.loadFrame(this.index());
    } else this.draw();
  }

  mark(input: HTMLInputElement) {
    const label = input.value.trim();
    if (label) {
      this.markers.update(markers => [...markers, { index: this.index(), label }].sort((a, b) => a.index - b.index));
      input.value = '';
    }
  }

  toggleExport(kind: string, selected: boolean) {
    this.exports.update(current => selected ? [...current, kind] : current.filter(item => item !== kind));
  }

  exportUrl(kind?: string) {
    const run = this.run();
    if (!run) return null;
    const params = new URLSearchParams({ include_face: String(this.faces()) });
    if (!kind) this.exports().forEach(item => params.append('kinds', item));
    return replayPath(run) + '/export' + (kind ? '/' + kind : '') + '?' + params;
  }

  mediaError() { this.error.set('Riproduzione non disponibile. Prova il fotogramma indicizzato o scarica il video.'); }

  redraw() { this.draw(); }

  seekComplete() {
    this.updateTime(this.primary.nativeElement.currentTime);
    this.draw();
  }

  timeUpdate() {
    if (typeof this.primary.nativeElement.requestVideoFrameCallback !== 'function') {
      this.updateTime(this.primary.nativeElement.currentTime);
    }
  }

  private scheduleFrame() {
    this.callback = this.primary.nativeElement.requestVideoFrameCallback((_, frame) => {
      this.updateTime(frame.mediaTime);
      this.scheduleFrame();
    });
  }

  private updateTime(time: number) {
    if (!this.replay() || this.snapshot() !== null || this.mode() === 'original') return;
    const index = frameAt(this.indexTimes, time, 0.000001);
    if (index !== this.index()) this.loadFrame(index);
    const second = this.secondary.nativeElement;
    if (this.mode() === 'compare' && second.readyState && Math.abs(second.currentTime - time) > 0.08) {
      second.currentTime = time;
    }
  }

  private resetPages() {
    this.pendingPages.forEach(request => request.unsubscribe());
    this.pendingPages.clear();
    this.pages.clear();
    this.frame.set(undefined);
  }

  private loadFrame(index: number) {
    this.index.set(index);
    const start = Math.floor(index / pageSize) * pageSize;
    this.frame.set(this.pages.get(start)?.[index - start]);
    this.draw();
    this.loadPage(start);
    if (this.pages.has(start)) this.prefetchNext(start);
  }

  private loadPage(start: number) {
    const run = this.run();
    if (!run || this.pages.has(start) || this.pendingPages.has(start)) return;
    const subscription = this.api.frames(run, start, this.options().face).pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: rows => {
        this.pendingPages.delete(start);
        this.pages.set(start, rows);
        if (this.pages.size > 8) this.pages.delete(this.pages.keys().next().value!);
        if (this.index() >= start && this.index() < start + pageSize) {
          this.frame.set(rows[this.index() - start]);
          this.draw();
          this.prefetchNext(start);
        }
      },
      error: error => { this.pendingPages.delete(start); this.error.set(problem(error)); },
    });
    this.pendingPages.set(start, subscription);
  }

  private prefetchNext(start: number) {
    const next = start + pageSize;
    if (next < this.indexTimes.length) this.loadPage(next);
  }

  private draw() {
    const replay = this.replay();
    if (!replay) return;
    const dynamic = this.mode() === 'clean'
      || (this.mode() === 'original' && this.snapshot() !== null);
    const still = this.stillUrl();
    const synchronized = still ? this.loadedStill === still : !this.primary.nativeElement.seeking;
    drawPose(this.canvas.nativeElement, dynamic && synchronized ? this.frame() : undefined,
      replay, this.options(), this.mode() === 'original');
  }
}
