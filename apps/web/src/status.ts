import { Component, input } from '@angular/core';

@Component({
  selector: 'gv-status',
  template: `
    @if (loading()) { <p role="status">Caricamento…</p> }
    @if (error()) { <p class="notice error" role="alert">{{ error() }}</p> }
    @if (message()) { <p class="notice" role="status">{{ message() }}</p> }
  `,
})
export class Status {
  readonly loading = input(false);
  readonly error = input('');
  readonly message = input('');
}
