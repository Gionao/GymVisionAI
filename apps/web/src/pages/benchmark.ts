import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize } from 'rxjs';
import { measured } from '../metrics';
import { Experiment, ResearchApi } from '../research-api';
import { problem } from '../state';
import { Status } from '../status';

@Component({
  imports: [Status],
  template: `
    <h1>Benchmark</h1>
    <p class="muted">Prestazioni osservate su fixture sintetiche. Le coperture descrivono l’output del modello.</p>
    <gv-status [loading]="loading()" [error]="error()" />
    @if (!loading() && !error() && !records().length) { <p>Nessun esperimento registrato.</p> }
    @if (records().length) {
      <label style="max-width: 20rem">Fixture
        <select #fixture [value]="selected()" (change)="selected.set(fixture.value)">
          <option value="illustration">Illustrazione</option><option value="blank">Frame vuoto</option>
          <option value="inverted">Illustrazione invertita</option><option value="occluded">Occlusione sintetica</option>
        </select>
      </label>
    }
    <div class="grid">
      @for (record of records(); track record.experiment + record.model.model_id) {
        <section class="panel">
          <h2>{{ record.model.model_id }}</h2>
          <p>{{ record.model.version }} · {{ record.model.profile }} · {{ record.resources.provider }}</p>
          <small>{{ record.experiment }} · {{ record.warmup_per_fixture }} warm-up e {{ record.iterations_per_fixture }} campioni per fixture</small>
          @if (record.fixtures[selected()]; as result) {
            <dl>
              <dt>Inferenza media / mediana / p95</dt><dd>{{ metric(result.mean_ms) }} / {{ metric(result.p50_ms) }} / {{ metric(result.p95_ms, 'ms') }}</dd>
              <dt>FPS di inferenza</dt><dd>{{ metric(result.inference_fps) }}</dd>
              <dt>Copertura del sottoinsieme comune</dt><dd>{{ result.diagnostics.core_available }} / {{ result.diagnostics.core_available + result.diagnostics.core_missing }}</dd>
              <dt>Piedi · mano sinistra · mano destra · viso</dt>
              <dd>{{ result.diagnostics.feet_available }} · {{ result.diagnostics.additional_coverage['left_hand'] ?? 0 }} · {{ result.diagnostics.additional_coverage['right_hand'] ?? 0 }} · {{ result.diagnostics.additional_coverage['face'] ?? 0 }}</dd>
              <dt>Accuratezza</dt><dd>{{ result.diagnostics.accuracy ? 'PCK ' + metric(result.diagnostics.accuracy.pck * 100, '%') : 'Non misurata' }}</dd>
            </dl>
          }
          <dl>
            <dt>Video, decodifica e inferenza</dt><dd>{{ metric(record.video.fps, 'FPS') }} · {{ metric(record.video.seconds, 's') }} · {{ record.video.frames }} frame</dd>
            <dt>Frame mancanti in decodifica</dt><dd>{{ record.video.missing_decoded_frames }}</dd>
            <dt>Durata totale e RAM campionata</dt><dd>{{ metric(record.resources.duration_seconds, 's') }} · {{ metric(record.resources.max_sampled_rss_bytes / 1048576, 'MiB') }}</dd>
            <dt>CPU processo, base un core</dt><dd>{{ metric(record.resources.process_cpu_percent_one_core, '%') }}</dd>
            <dt>GPU, VRAM, energia e drop camera</dt><dd>Non misurati</dd>
          </dl>
        </section>
      }
    </div>
  `,
})
export class Benchmark {
  private readonly api = inject(ResearchApi);
  private readonly destroy = inject(DestroyRef);
  readonly metric = measured;
  readonly loading = signal(true);
  readonly error = signal('');
  readonly records = signal<Experiment[]>([]);
  readonly selected = signal('illustration');

  constructor() {
    this.api.experiments().pipe(takeUntilDestroyed(this.destroy), finalize(() => this.loading.set(false)))
      .subscribe({ next: records => this.records.set(records), error: error => this.error.set(problem(error)) });
  }
}
