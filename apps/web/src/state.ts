import { HttpErrorResponse } from '@angular/common/http';
import type { JobState } from './api';

export const jobLabels: Record<JobState, string> = {
  queued: 'In coda', running: 'In corso', completed: 'Completata',
  failed: 'Fallita', cancelled: 'Annullata', interrupted: 'Interrotta',
};

export function pending(state: JobState): boolean {
  return state === 'queued' || state === 'running';
}

export function problem(error: unknown): string {
  if (!(error instanceof HttpErrorResponse) || error.status === 0 || error.status >= 500) {
    return 'Servizio non disponibile. Verifica i processi locali e riprova.';
  }
  const message = error.error?.error?.message ?? error.error?.detail;
  return typeof message === 'string' ? message : `Operazione non riuscita (HTTP ${error.status}).`;
}
