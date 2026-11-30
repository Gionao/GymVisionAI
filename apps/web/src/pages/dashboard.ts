import { DatePipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, finalize, forkJoin, of } from 'rxjs';
import { Api, Diagnostics, Job, Model } from '../api';
import { jobLabels } from '../state';
import { Status } from '../status';

@Component({
  imports: [DatePipe, RouterLink, Status],
  template: `
    <h1>Dashboard</h1>
    <p class="muted">Stato dei servizi e attività recenti.</p>
    <div class="actions"><a class="button primary" routerLink="/nuova-analisi">Nuova analisi</a><a class="button" routerLink="/live">Apri Live Studio</a><button type="button" (click)="load()" [disabled]="loading()">Aggiorna</button></div>
    <gv-status [loading]="loading()" />
    <div class="grid">
      <section class="panel"><h2>API</h2><span class="metric">{{ summary()?.diagnostics ? 'Disponibile' : summary() ? 'Non disponibile' : 'In verifica' }}</span></section>
      <section class="panel"><h2>PostgreSQL</h2><span class="metric">{{ summary()?.health ? 'Pronto' : summary()?.diagnostics?.database === 'reachable' ? 'Raggiungibile, verificare le migrazioni' : summary() ? 'Non verificato' : 'In verifica' }}</span></section>
      <section class="panel"><h2>Inferenza pose</h2><span class="metric">{{ summary()?.diagnostics?.verified_pose_device === 'cpu' ? 'CPU verificata' : 'Non verificata' }}</span><span class="muted">GPU pose non verificata</span></section>
      <section class="panel"><h2>Modelli integrati</h2>
        @if (summary()?.models; as models) {
          <ul class="rows">@for (model of models; track model.id) { <li>{{ model.id }}</li> } @empty { <li>Nessun modello integrato.</li> }</ul>
        } @else { <p>{{ summary() ? 'Catalogo non disponibile.' : 'In verifica' }}</p> }
      </section>
    </div>
    <section class="panel"><h2>Analisi recenti</h2>
      @if (summary(); as data) {
        @if (data.jobs; as jobs) {
          <ul class="rows">@for (job of jobs; track job.id) {
            <li class="split"><a routerLink="/archivio" [queryParams]="{analisi: job.id}">{{ job.created_at | date:'short' }}</a><span>{{ labels[job.state] }}</span></li>
          } @empty { <li>Nessuna analisi registrata.</li> }</ul>
        } @else { <gv-status error="Analisi recenti non disponibili." /> }
      }
    </section>
  `,
})
export class Dashboard {
  private readonly api = inject(Api);
  private readonly destroy = inject(DestroyRef);
  readonly labels = jobLabels;
  readonly loading = signal(false);
  readonly summary = signal<{ health: unknown; diagnostics: Diagnostics | null; models: Model[] | null; jobs: Job[] | null } | null>(null);

  constructor() { this.load(); }

  load() {
    this.loading.set(true);
    forkJoin({
      health: this.api.health().pipe(catchError(() => of(null))),
      diagnostics: this.api.diagnostics().pipe(catchError(() => of(null))),
      models: this.api.models().pipe(catchError(() => of(null))),
      jobs: this.api.jobs().pipe(catchError(() => of(null))),
    }).pipe(takeUntilDestroyed(this.destroy), finalize(() => this.loading.set(false))).subscribe(data => {
      this.summary.set({ ...data, models: data.models?.filter(model => model.status === 'integrated') ?? null, jobs: data.jobs?.slice(0, 6) ?? null });
    });
  }
}
