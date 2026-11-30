import { HttpEventType } from '@angular/common/http';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subscription, catchError, exhaustMap, finalize, forkJoin, of, takeWhile, timer } from 'rxjs';
import { Api, Athlete, Job, Model } from '../api';
import { jobLabels, pending, problem } from '../state';
import { Status } from '../status';

@Component({
  imports: [Status],
  template: `
    <h1>Nuova analisi</h1>
    <p class="muted">Carica un filmato di un atleta di test adulto con consenso attivo.</p>
    <gv-status [loading]="loading()" [error]="error()" [message]="message()" />
    <form class="panel" (submit)="submit($event, media.files?.[0], athlete.value, model.value, equipment.value)">
      <h2>Filmato e configurazione</h2>
      <fieldset [disabled]="loading() || uploading() || submitting() || active()" class="form-fields">
        <div class="grid">
          <label>Filmato MP4 o MOV <input #media type="file" accept=".mp4,.mov,video/mp4,video/quicktime" required></label>
          <label>Atleta di test <select #athlete required><option value="">Seleziona un atleta</option>
            @for (entry of athletes(); track entry.id) { <option [value]="entry.id">{{ entry.pseudonym }}</option> }
          </select></label>
          <label>Modello <select #model required><option value="">Seleziona un modello</option>
            @for (entry of models(); track entry.id) { <option [value]="entry.id">{{ entry.id }}</option> }
          </select></label>
          <label>Attrezzo (metadato facoltativo) <input #equipment maxlength="80"></label>
        </div>
        @if (!loading() && !athletes().length) { <p>Nessun atleta disponibile. Registra atleta e consenso tramite l’API locale.</p> }
        @if (!loading() && !models().length) { <p>Nessun modello utilizzabile.</p> }
        <button type="submit" class="primary" [disabled]="!models().length || !athletes().length">Avvia analisi</button>
      </fieldset>
    </form>
    @if (uploading()) {
      <section class="panel"><h2>Caricamento filmato</h2>
        <label>Avanzamento <progress max="100" [attr.value]="percent()"></progress></label>
        <button type="button" (click)="cancelUpload()">Annulla caricamento</button>
      </section>
    }
    @if (job(); as current) {
      <section class="panel"><h2>Stato dell’analisi</h2>
        <p role="status">{{ labels[current.state] }}{{ current.cancel_requested && active() ? ' · Annullamento richiesto' : '' }}</p>
        @if (active()) { <button type="button" [disabled]="cancelling() || current.cancel_requested" (click)="cancelJob(current)">Annulla analisi</button> }
      </section>
    }
  `,
})
export class Analysis {
  private readonly api = inject(Api);
  private readonly destroy = inject(DestroyRef);
  private upload?: Subscription;
  private polling?: Subscription;
  private attempt?: { signature: string; key: string };
  readonly labels = jobLabels;
  readonly loading = signal(true);
  readonly athletes = signal<Athlete[]>([]);
  readonly models = signal<Model[]>([]);
  readonly error = signal('');
  readonly message = signal('');
  readonly uploading = signal(false);
  readonly submitting = signal(false);
  readonly cancelling = signal(false);
  readonly percent = signal<number | null>(null);
  readonly job = signal<Job | null>(null);

  constructor() {
    forkJoin({ athletes: this.api.athletes(), models: this.api.models() }).pipe(
      takeUntilDestroyed(this.destroy), finalize(() => this.loading.set(false)),
    ).subscribe({
      next: data => {
        this.athletes.set(data.athletes);
        this.models.set(data.models.filter(model => model.status === 'integrated' && model.profiles?.length));
      },
      error: error => this.error.set(problem(error)),
    });
  }

  active() {
    const job = this.job();
    return job !== null && pending(job.state);
  }

  submit(event: Event, file: File | undefined, athleteId: string, modelId: string, equipment: string) {
    event.preventDefault();
    if (this.uploading() || this.submitting() || this.active()) return;
    const profile = this.models().find(model => model.id === modelId)?.profiles?.[0];
    if (!file || !/\.(mp4|mov)$/i.test(file.name) || !athleteId || !profile) {
      this.error.set('Seleziona un file MP4 o MOV, un atleta e un modello.');
      return;
    }
    const apparatus = equipment.trim() || null;
    this.job.set(null);
    this.error.set('');
    this.message.set('');
    this.percent.set(null);
    this.uploading.set(true);
    this.upload = this.api.upload(athleteId, file).pipe(
      takeUntilDestroyed(this.destroy), finalize(() => this.uploading.set(false)),
    ).subscribe({
      next: event => {
        if (event.type === HttpEventType.UploadProgress && event.total) {
          this.percent.set(Math.round(event.loaded * 100 / event.total));
        }
        if (event.type !== HttpEventType.Response || !event.body) return;
        const videoId = event.body.id;
        const signature = JSON.stringify([videoId, modelId, profile, apparatus]);
        if (this.attempt?.signature !== signature) this.attempt = { signature, key: crypto.randomUUID() };
        this.submitting.set(true);
        this.api.analyze(videoId, modelId, profile, apparatus, this.attempt.key).pipe(
          takeUntilDestroyed(this.destroy), finalize(() => this.submitting.set(false)),
        ).subscribe({
          next: job => {
            this.attempt = undefined;
            this.message.set('Richiesta inviata.');
            this.job.set(job);
            this.poll(job.id);
          },
          error: error => this.error.set(problem(error)),
        });
      },
      error: error => this.error.set(problem(error)),
    });
  }

  cancelUpload() {
    this.upload?.unsubscribe();
    this.message.set('Caricamento annullato.');
  }

  cancelJob(job: Job) {
    this.cancelling.set(true);
    this.api.cancel(job.id).pipe(
      takeUntilDestroyed(this.destroy), finalize(() => this.cancelling.set(false)),
    ).subscribe({
      next: updated => {
        this.error.set('');
        this.polling?.unsubscribe();
        this.job.set(updated);
        this.poll(updated.id);
      },
      error: error => this.error.set(problem(error)),
    });
  }

  private poll(id: string) {
    if (!this.active()) return;
    this.polling = timer(1000, 1500).pipe(
      exhaustMap(() => this.api.job(id).pipe(catchError(error => {
        this.error.set(problem(error));
        return of(null);
      }))),
      takeWhile(job => job === null || pending(job.state), true),
      takeUntilDestroyed(this.destroy),
    ).subscribe(job => {
      if (job) {
        this.error.set('');
        this.job.set(job);
      }
    });
  }
}
