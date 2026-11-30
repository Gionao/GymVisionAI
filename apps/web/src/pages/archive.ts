import { DatePipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, finalize, forkJoin, of, switchMap } from 'rxjs';
import { Api, Capture, Job, Result, Video } from '../api';
import { measured } from '../metrics';
import { jobLabels, problem } from '../state';
import { Status } from '../status';

@Component({
  imports: [DatePipe, RouterLink, Status],
  template: `
    <h1>Archivio</h1>
    <gv-status [loading]="loading()" [error]="error()" />
    <div class="grid">
      <section class="panel"><h2>Filmati</h2>
        @if (data()?.videos; as videos) { <ul class="rows">@for (video of videos; track video.id) {
          <li><a [href]="'/api/v1/videos/' + video.id + '/download'">Scarica filmato</a><br><small>{{ video.created_at | date:'short' }} · {{ format(video.size_bytes, 'byte') }} · {{ video.id }}</small></li>
        } @empty { <li>Nessun filmato accessibile.</li> }</ul> }
      </section>
      <section class="panel"><h2>Sessioni live</h2>
        @if (data()?.sessions; as sessions) { <ul class="rows">@for (session of sessions; track session.id) {
          <li>{{ session.created_at | date:'short' }} · {{ session.ended_at ? 'Conclusa' : 'Senza chiusura registrata' }}<br><small>Camera {{ session.camera_id }}</small></li>
        } @empty { <li>Nessuna sessione accessibile.</li> }</ul> }
      </section>
      <section class="panel"><h2>Analisi</h2>
        @if (data()?.jobs; as jobs) { <ul class="rows">@for (job of jobs; track job.id) {
          <li><a routerLink="/archivio" [queryParams]="{analisi: job.id}">{{ job.created_at | date:'short' }}</a> · {{ labels[job.state] }}</li>
        } @empty { <li>Nessuna analisi accessibile.</li> }</ul> }
      </section>
    </div>
    @if (selected()) {
      <section class="panel"><h2>Risultato dell’analisi</h2>
        <gv-status [loading]="resultLoading()" [error]="resultError()" />
        @if (result(); as entry) {
          <p>{{ labels[entry.job.state] }}</p>
          @if (entry.run; as run) {
            @if (entry.artifacts.length) {
              <a class="button primary" [routerLink]="['/player', entry.job.video_id]" [queryParams]="{run: run.id}">Apri player ed esportazioni</a>
            }
            <p>Modello {{ run.configuration.model_id ?? 'Non registrato' }} · Durata {{ format(run.duration_ms, 'ms') }}</p>
            @if (run.configuration.apparatus) { <p>Attrezzo {{ run.configuration.apparatus }}</p> }
            @if (run.error_code) { <p class="notice error">Errore di elaborazione ({{ run.error_code }})</p> }
          }
          <ul class="rows">@for (artifact of entry.artifacts; track artifact.id) {
            <li><a [href]="'/api/v1/analyses/' + entry.job.id + '/artifacts/' + artifact.id">Scarica artefatto {{ artifact.kind }}</a></li>
          } @empty { <li>Nessun artefatto disponibile.</li> }</ul>
        }
      </section>
    }
  `,
})
export class Archive {
  private readonly api = inject(Api);
  private readonly destroy = inject(DestroyRef);
  readonly labels = jobLabels;
  readonly format = measured;
  readonly loading = signal(true);
  readonly error = signal('');
  readonly data = signal<{videos: Video[] | null; sessions: Capture[] | null; jobs: Job[] | null} | null>(null);
  readonly selected = signal(false);
  readonly resultLoading = signal(false);
  readonly resultError = signal('');
  readonly result = signal<Result | null>(null);

  constructor() {
    const route = inject(ActivatedRoute);
    forkJoin({
      videos: this.api.videos().pipe(catchError(() => of(null))),
      sessions: this.api.sessions().pipe(catchError(() => of(null))),
      jobs: this.api.jobs().pipe(catchError(() => of(null))),
    }).pipe(takeUntilDestroyed(this.destroy), finalize(() => this.loading.set(false))).subscribe(data => {
      this.data.set(data);
      const missing = [data.videos === null ? 'filmati' : '', data.sessions === null ? 'sessioni' : '', data.jobs === null ? 'analisi' : ''].filter(Boolean);
      if (missing.length) this.error.set('Dati non disponibili (' + missing.join(', ') + ').');
    });
    route.queryParamMap.pipe(switchMap(params => {
      const id = params.get('analisi');
      this.selected.set(id !== null);
      this.result.set(null);
      this.resultError.set('');
      this.resultLoading.set(id !== null);
      return id ? this.api.result(encodeURIComponent(id)).pipe(catchError(error => {
        this.resultError.set(problem(error));
        return of(null);
      })) : of(null);
    }), takeUntilDestroyed(this.destroy)).subscribe(data => {
      this.result.set(data);
      this.resultLoading.set(false);
    });
  }
}
