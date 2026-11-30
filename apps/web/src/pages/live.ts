import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Observable, catchError, exhaustMap, finalize, forkJoin, map, of, timer } from 'rxjs';
import { Api, Athlete, Camera, LiveStatus, SourceSelection } from '../api';
import { CounterSample, counterRate, measured } from '../metrics';
import { problem } from '../state';
import { Status } from '../status';

@Component({
  imports: [Status],
  template: `
    <h1>Live Studio</h1>
    <p class="muted">Una sorgente attiva alla volta. Operatore e anteprime su loopback.</p>
    <gv-status [loading]="loading()" [error]="serviceError()" />
    <gv-status [error]="error()" [message]="message()" />
    <section class="panel"><h2>Sorgente e acquisizione</h2>
      <form (submit)="start($event, {
        source: source(), index: index.valueAsNumber || 0, width: width.valueAsNumber || 0,
        height: height.valueAsNumber || 0, fps: fps.valueAsNumber || 0,
        camera_id: camera.value || null, athlete_id: athlete.value || null
      })">
        <fieldset [disabled]="busy() || !status() || sessionBusy() || !!pairUrl()" class="form-fields">
          <div class="grid">
            <label for="capture-source">Sorgente <select id="capture-source" required (change)="source.set(choice.value)" #choice>
              <option value="">Seleziona una sorgente</option>
              @for (item of sources(); track item) { <option [value]="item">{{ sourceLabels[item] ?? item }}</option> }
              @if (mobile()) { <option value="mobile">Smartphone WebRTC</option> }
            </select></label>
            <label>Camera registrata <select #camera [required]="needsConsent()"><option value="">Seleziona una camera</option>
              @for (entry of cameras(); track entry.id) { <option [value]="entry.id">{{ entry.label }}</option> }
            </select></label>
            <label>Atleta di test <select #athlete [required]="needsConsent()"><option value="">Seleziona un atleta</option>
              @for (entry of athletes(); track entry.id) { <option [value]="entry.id">{{ entry.pseudonym }}</option> }
            </select></label>
          </div>
          <div class="grid" [hidden]="source() !== 'windows'">
            <label>Indice dispositivo <input #index type="number" min="0" max="31" value="0"></label>
            <label>Larghezza (px) <input #width type="number" min="0" max="3840" placeholder="Automatica"></label>
            <label>Altezza (px) <input #height type="number" min="0" max="2160" placeholder="Automatica"></label>
            <label>FPS richiesti <input #fps type="number" min="0" max="120" placeholder="Automatici"></label>
          </div>
          <div class="actions">
            <button type="submit" class="primary">{{ source() === 'mobile' ? 'Genera QR di pairing' : 'Avvia sorgente' }}</button>
            @if (source() === 'windows') { <button type="button" (click)="scan()">Cerca dispositivi</button> }
          </div>
          @if (deviceIndices(); as indices) { <p>{{ indices.length ? 'Dispositivi rilevati: ' + indices.join(', ') : 'Nessun dispositivo rilevato.' }}</p> }
        </fieldset>
      </form>
      @if (!mobile() && status()) { <p class="muted">Pairing mobile non configurato sul servizio live.</p> }
      @if (pairUrl(); as url) {
        <div class="notice">
          @if (qrUrl(); as qr) { <img class="qr" [src]="qr" alt="QR per collegare lo smartphone"> }
          <a [href]="url" target="_blank" rel="noopener noreferrer">Apri pagina mobile di pairing</a>
          <button type="button" (click)="command('revoke')" [disabled]="busy()">Revoca pairing</button>
        </div>
      }
      @if (status(); as current) {
        <p>Stato sorgente <strong>{{ stateLabels[current.state] ?? current.state }}</strong></p>
        @if (sessionBusy()) {
          <div class="actions"><button type="button" (click)="command('stop')" [disabled]="busy()">Arresta sorgente</button></div>
        }
        @if (current.state === 'active') {
          <div class="actions">
            <button type="button" (click)="command(recording() ? 'consumers/record/stop' : 'record')" [disabled]="busy()">{{ recording() ? 'Ferma registrazione' : 'Registra' }}</button>
            <button type="button" (click)="command(inferring() ? 'consumers/pose/stop' : 'infer')" [disabled]="busy()">{{ inferring() ? 'Ferma inferenza' : 'Avvia inferenza' }}</button>
          </div>
        }
      }
    </section>
    <section class="panel"><h2>Anteprima e metriche</h2>
      <div class="grid">
        <figure><figcaption>Camera</figcaption>
          @if (preview(); as url) { <img class="frame" [src]="url" alt="Ultimo fotogramma della camera"> }
          @else { <p>Nessun fotogramma disponibile.</p> }
        </figure>
        @if (overlayEnabled) { <figure><figcaption>Overlay posa</figcaption>
          @if (overlay(); as url) { <img class="frame" [src]="url" alt="Ultimo fotogramma con overlay di posa"> }
          @else { <p>Nessun overlay disponibile.</p> }
        </figure> }
      </div>
      <dl class="grid">
        <div><dt>Camera</dt><dd>{{ format(status()?.observed_fps, 'FPS') }}</dd></div>
        <div><dt>Inferenza</dt><dd>{{ format(aiFps(), 'FPS') }}</dd></div>
        <div><dt>Latenza posa</dt><dd>{{ format(latency(), 'ms') }}</dd></div>
        <div><dt>Frame persi alla sorgente</dt><dd>{{ format(status()?.source_dropped) }}</dd></div>
        <div><dt>Frame saltati dalla posa</dt><dd>{{ format(status()?.consumers?.pose?.skipped) }}</dd></div>
        <div><dt>Accelerazione GPU</dt><dd>Non verificata per la posa live</dd></div>
        @if (status()?.consumers?.record; as record) { <div><dt>Registrazione</dt><dd>{{ stateLabels[record.state] ?? record.state }}</dd></div> }
        @if (status()?.consumers?.pose; as pose) { <div><dt>Posa CPU</dt><dd>{{ stateLabels[pose.state] ?? pose.state }}</dd></div> }
      </dl>
    </section>
  `,
})
export class Live {
  private readonly api = inject(Api);
  private readonly destroy = inject(DestroyRef);
  private sample: CounterSample | null = null;
  private pairTimer?: ReturnType<typeof setTimeout>;
  readonly format = measured;
  readonly overlayEnabled = localStorage.getItem('gymvision-overlay') !== 'off';
  readonly loading = signal(true);
  readonly busy = signal(false);
  readonly serviceError = signal('');
  readonly error = signal('');
  readonly message = signal('');
  readonly source = signal('');
  readonly status = signal<LiveStatus | null>(null);
  readonly athletes = signal<Athlete[]>([]);
  readonly cameras = signal<Camera[]>([]);
  readonly sources = signal<string[]>([]);
  readonly mobile = signal(false);
  readonly deviceIndices = signal<number[] | null>(null);
  readonly preview = signal('');
  readonly overlay = signal('');
  readonly pairUrl = signal('');
  readonly qrUrl = signal('');
  readonly aiFps = signal<number | null>(null);
  readonly sourceLabels: Partial<Record<string, string>> = { synthetic: 'Fixture sintetica', windows: 'Dispositivo Windows', file: 'Fixture locale configurata', rtmp: 'RTMP sperimentale' };
  readonly stateLabels: Partial<Record<string, string>> = { idle: 'Inattiva', opening: 'In avvio', reconnecting: 'Riconnessione', consent_required: 'Consenso richiesto', consent_revoked: 'Consenso revocato', timeout: 'Sorgente scaduta', persistence_failed: 'Errore di persistenza', release_failed: 'Errore di rilascio', active: 'Attiva', stopping: 'In arresto', stopped: 'Arrestata', finished: 'Conclusa', overflow: 'Sovraccarico', failed: 'Errore', disconnected: 'Disconnessa', ended: 'Conclusa' };

  constructor() {
    this.destroy.onDestroy(() => {
      this.clearPair();
      this.image(this.preview, null);
      this.image(this.overlay, null);
    });
    forkJoin({ athletes: this.api.athletes(), cameras: this.api.cameras() }).pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: data => {
        this.athletes.set(data.athletes);
        this.cameras.set(data.cameras.filter(camera => camera.enabled));
      },
      error: error => this.error.set(problem(error)),
    });
    timer(0, 700).pipe(exhaustMap(() => this.api.liveStatus().pipe(
      catchError(() => of(null)),
      exhaustMap(status => {
        const sources = status && !this.sources().length ? this.api.sources().pipe(catchError(() => of(null))) : of(null);
        return forkJoin({
          status: of(status), sources,
          preview: status?.state === 'active' ? this.api.frame('preview').pipe(catchError(() => of(null))) : of(null),
          overlay: status?.state === 'active' && this.overlayEnabled ? this.api.frame('overlay').pipe(catchError(() => of(null))) : of(null),
        });
      }),
    )), takeUntilDestroyed(this.destroy)).subscribe(data => {
      this.loading.set(false);
      this.serviceError.set(data.status ? '' : 'Servizio live non raggiungibile. Avvia il servizio di cattura sul PC.');
      this.setStatus(data.status);
      if (!data.status) {
        this.sources.set([]);
        this.mobile.set(false);
        this.clearPair();
      }
      if (data.sources) {
        this.sources.set(data.sources.sources);
        this.mobile.set(data.sources.mobile);
      }
      this.image(this.preview, data.preview);
      this.image(this.overlay, data.overlay);
    });
  }

  sessionBusy() {
    return ['opening', 'active', 'reconnecting'].includes(this.status()?.state ?? '');
  }
  recording() { return this.status()?.consumers.record?.state === 'active'; }
  inferring() { return this.status()?.consumers.pose?.state === 'active'; }
  needsConsent() { return !['', 'synthetic', 'file'].includes(this.source()); }
  latency() {
    const ns = this.status()?.consumers.pose?.latency_ns;
    return ns == null ? null : ns / 1e6;
  }

  scan() {
    this.perform(this.api.devices(), devices => this.deviceIndices.set(devices.map(device => device.index)));
  }

  start(event: Event, selection: SourceSelection) {
    event.preventDefault();
    if (this.busy() || this.sessionBusy() || this.pairUrl()) return;
    if (selection.source === 'mobile') {
      this.perform(this.api.pair(selection).pipe(exhaustMap(pair =>
        this.api.qr(pair.url).pipe(catchError(() => of(null)), map(qr => ({ pair, qr }))),
      )), ({ pair, qr }) => {
        this.pairUrl.set(pair.url);
        this.image(this.qrUrl, qr);
        this.pairTimer = setTimeout(() => this.clearPair(), pair.expires_in_seconds * 1000);
        if (!qr) this.error.set('QR non disponibile. Usa il link di pairing.');
      });
    } else {
      this.perform(this.api.selectSource(selection), () => this.message.set('Sorgente avviata.'));
    }
  }

  command(command: Parameters<Api['liveCommand']>[0]) {
    this.perform(this.api.liveCommand(command), () => {
      if (command === 'stop' || command === 'revoke') this.clearPair();
      this.message.set('Comando ricevuto.');
    });
  }

  private perform<T>(request: Observable<T>, success: (value: T) => void) {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    request.pipe(takeUntilDestroyed(this.destroy), finalize(() => this.busy.set(false)))
      .subscribe({ next: success, error: error => this.error.set(problem(error)) });
  }

  private setStatus(status: LiveStatus | null) {
    this.status.set(status);
    const pose = status?.consumers.pose;
    const sample = status?.source_id && pose?.state === 'active' && pose.completed > 0
      ? { identity: status.source_id, count: pose.completed, timeMs: performance.now() } : null;
    this.aiFps.set(sample ? counterRate(this.sample, sample) : null);
    this.sample = sample;
    if (status?.state === 'active' && this.pairUrl()) this.clearPair();
  }

  private image(target: typeof this.preview, blob: Blob | null) {
    const previous = target();
    target.set(blob?.size ? URL.createObjectURL(blob) : '');
    if (previous) URL.revokeObjectURL(previous);
  }

  private clearPair() {
    clearTimeout(this.pairTimer);
    this.pairUrl.set('');
    this.image(this.qrUrl, null);
  }
}
