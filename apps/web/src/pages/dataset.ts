import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Observable, finalize, forkJoin } from 'rxjs';
import { Api, Video } from '../api';
import { DatasetEntry, DatasetVersion, ResearchApi } from '../research-api';
import { problem } from '../state';
import { Status } from '../status';

@Component({
  imports: [Status],
  templateUrl: './dataset.html',
})
export class Dataset {
  private readonly research = inject(ResearchApi);
  private readonly api = inject(Api);
  private readonly destroy = inject(DestroyRef);

  readonly loading = signal(true);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly message = signal('');
  readonly videos = signal<Video[]>([]);
  readonly versions = signal<DatasetVersion[]>([]);
  readonly entries = signal<DatasetEntry[]>([]);
  readonly confirmId = signal<string | null>(null);

  constructor() {
    forkJoin({ videos: this.api.videos(), versions: this.research.versions() }).pipe(
      takeUntilDestroyed(this.destroy), finalize(() => this.loading.set(false)),
    ).subscribe({
      next: data => { this.videos.set(data.videos); this.versions.set(data.versions); },
      error: error => this.error.set(problem(error)),
    });
  }

  add(event: Event, form: HTMLFormElement) {
    event.preventDefault();
    const values = new FormData(form);
    const read = (key: string) => String(values.get(key) ?? '').trim();
    const optional = (key: string) => read(key) || null;
    const entry: DatasetEntry = {
      video_id: read('video'), discipline: read('discipline'), apparatus: read('apparatus'),
      element: read('element'), level: optional('level'), view: read('view'), camera: optional('camera'),
      light: read('light'), quality: read('quality'), occlusion: read('occlusion'), origin: read('origin'),
      session_code: optional('session'), gym_code: optional('gym'), training_authorization_ref: optional('training'),
    };
    if (this.entries().some(item => item.video_id === entry.video_id)) return;
    this.entries.update(items => [...items, entry]);
    form.reset();
  }

  remove(id: string) { this.entries.update(items => items.filter(item => item.video_id !== id)); }

  create(name: string) {
    if (!name.trim() || !this.entries().length) return;
    this.perform(this.research.create(name.trim(), this.entries()), 'Versione registrata.', () => this.entries.set([]));
  }

  revoke(id: string) { this.perform(this.research.revoke(id), 'Versione revocata. Verifica le copie esportate.'); }

  revokeTraining(reference: string) {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    this.research.revokeTraining(reference.trim()).pipe(takeUntilDestroyed(this.destroy),
      finalize(() => this.busy.set(false))).subscribe({
        next: result => {
          const affected = new Map(result.affected_versions.map(item => [item.id, item]));
          this.versions.update(items => items.map(item => affected.get(item.id) ?? item));
          this.message.set(`Autorizzazione training revocata. Versioni coinvolte: ${result.affected_versions.length}.`);
        },
        error: error => this.error.set(problem(error)),
      });
  }

  confirmDeletion(id: string) {
    this.perform(this.research.confirmDeletion(id), 'Verifica delle copie registrata.', () => this.confirmId.set(null));
  }

  private perform(request: Observable<DatasetVersion>, message: string, after?: () => void) {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    request.pipe(takeUntilDestroyed(this.destroy), finalize(() => this.busy.set(false))).subscribe({
      next: version => {
        this.versions.update(items => [version, ...items.filter(item => item.id !== version.id)]);
        this.message.set(message);
        after?.();
      },
      error: error => this.error.set(problem(error)),
    });
  }
}
