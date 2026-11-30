import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, finalize, forkJoin, of } from 'rxjs';
import { Api, Camera, Diagnostics, Model } from '../api';
import { Status } from '../status';

@Component({
  imports: [Status],
  template: `
    <h1>Impostazioni</h1>
    <div class="actions"><button type="button" [disabled]="loading()" (click)="load()">Aggiorna diagnostica</button></div>
    <gv-status [loading]="loading()" />
    @if (data(); as settings) {
      <div class="grid">
        <section class="panel"><h2>Camere registrate</h2>
          @if (settings.cameras; as cameras) { <ul class="rows">@for (camera of cameras; track camera.id) {
            <li>{{ camera.label }} · {{ camera.enabled ? 'Abilitata' : 'Disabilitata' }}</li>
          } @empty { <li>Nessuna camera registrata.</li> }</ul> }
          @else { <gv-status error="Registro delle camere non disponibile." /> }
        </section>
        <section class="panel"><h2>Modelli di posa</h2>
          @if (settings.models; as models) { <ul class="rows">@for (model of models; track model.id) {
            <li>{{ model.id }} <small>{{ labels[model.status] ?? model.status }} · {{ model.backend }}</small></li>
          } @empty { <li>Nessun modello registrato.</li> }</ul> }
          @else { <gv-status error="Catalogo dei modelli non disponibile." /> }
        </section>
        <section class="panel"><h2>Diagnostica</h2>
          @if (settings.diagnostics; as diagnostics) {
            <p>PostgreSQL {{ diagnostics.database === 'reachable' ? 'raggiungibile' : 'non raggiungibile' }}.</p>
            <p>Interprete pose {{ diagnostics.pose_interpreter_present ? 'presente' : 'assente' }}.</p>
            <p>CPU indicata dall’API per l’inferenza. GPU pose non verificata.</p>
          } @else { <gv-status error="Diagnostica non disponibile." /> }
        </section>
      </div>
    }
    <section class="panel"><h2>Overlay</h2>
      <label class="inline"><input type="checkbox" [checked]="overlay()" (change)="toggleOverlay()"> Mostra l’overlay in Live Studio</label>
    </section>
  `,
})
export class Settings {
  private readonly api = inject(Api);
  private readonly destroy = inject(DestroyRef);
  readonly loading = signal(false);
  readonly overlay = signal(localStorage.getItem('gymvision-overlay') !== 'off');
  readonly labels: Partial<Record<string, string>> = { integrated: 'Integrato', candidate: 'Candidato', blocked: 'Bloccato' };
  readonly data = signal<{ cameras: Camera[] | null; models: Model[] | null; diagnostics: Diagnostics | null } | null>(null);

  constructor() { this.load(); }

  load() {
    this.loading.set(true);
    forkJoin({
      cameras: this.api.cameras().pipe(catchError(() => of(null))),
      models: this.api.models().pipe(catchError(() => of(null))),
      diagnostics: this.api.diagnostics().pipe(catchError(() => of(null))),
    }).pipe(takeUntilDestroyed(this.destroy), finalize(() => this.loading.set(false)))
      .subscribe(data => this.data.set(data));
  }

  toggleOverlay() {
    this.overlay.update(value => !value);
    localStorage.setItem('gymvision-overlay', this.overlay() ? 'on' : 'off');
  }
}
