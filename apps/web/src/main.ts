import { provideHttpClient } from '@angular/common/http';
import { Component, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideRouter, RouterLink, RouterLinkActive, RouterOutlet, Routes } from '@angular/router';
import { provideLocaleData } from './locale';

const routes: Routes = [
  { path: '', title: 'Dashboard · GymVision', loadComponent: () => import('./pages/dashboard').then(m => m.Dashboard) },
  { path: 'nuova-analisi', title: 'Nuova analisi · GymVision', loadComponent: () => import('./pages/analysis').then(m => m.Analysis) },
  { path: 'live', title: 'Live Studio · GymVision', loadComponent: () => import('./pages/live').then(m => m.Live) },
  { path: 'player/:video', title: 'Player · GymVision', loadComponent: () => import('./pages/replay').then(m => m.ReplayPage) },
  { path: 'archivio', title: 'Archivio · GymVision', loadComponent: () => import('./pages/archive').then(m => m.Archive) },
  { path: 'dataset', title: 'Dataset · GymVision', loadComponent: () => import('./pages/availability').then(m => m.Dataset) },
  { path: 'benchmark', title: 'Benchmark · GymVision', loadComponent: () => import('./pages/availability').then(m => m.Benchmark) },
  { path: 'impostazioni', title: 'Impostazioni · GymVision', loadComponent: () => import('./pages/settings').then(m => m.Settings) },
  { path: '**', redirectTo: '' },
];

@Component({
  selector: 'gymvision-root',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  template: `
    <div class="shell" [class.dark]="dark()">
      <a class="skip" href="#content" (click)="focusContent($event)">Vai al contenuto</a>
      <aside>
        <a routerLink="/" class="brand"><span aria-hidden="true">GV</span> GymVision <small>AI</small></a>
        <nav aria-label="Navigazione principale">
          @for (item of links; track item.path) {
            <a [routerLink]="item.path" routerLinkActive="selected" [routerLinkActiveOptions]="{exact: true}" ariaCurrentWhenActive="page">{{ item.label }}</a>
          }
        </nav>
        <button type="button" class="theme" [attr.aria-pressed]="dark()" (click)="toggleTheme()">Tema scuro</button>
      </aside>
      <main id="content" tabindex="-1"><router-outlet (activate)="routeActivated()"/></main>
    </div>
  `,
})
class App {
  private initialRoute = true;
  readonly dark = signal(localStorage.getItem('gymvision-theme') === 'dark');
  readonly links = [
    { path: '/', label: 'Dashboard' }, { path: '/nuova-analisi', label: 'Nuova analisi' },
    { path: '/live', label: 'Live Studio' }, { path: '/archivio', label: 'Archivio' },
    { path: '/dataset', label: 'Dataset' }, { path: '/benchmark', label: 'Benchmark' },
    { path: '/impostazioni', label: 'Impostazioni' },
  ];

  toggleTheme() {
    this.dark.update(value => !value);
    localStorage.setItem('gymvision-theme', this.dark() ? 'dark' : 'light');
  }

  routeActivated() {
    if (!this.initialRoute) this.focusContent();
    this.initialRoute = false;
  }

  focusContent(event?: Event) {
    event?.preventDefault();
    document.getElementById('content')?.focus();
  }
}

bootstrapApplication(App, {
  providers: [provideRouter(routes), provideHttpClient(), ...provideLocaleData()],
}).catch((error: unknown) => console.error(error));
