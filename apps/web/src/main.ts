import { Component } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';

@Component({
  selector: 'gymvision-root',
  template: '<main><h1>GymVision AI</h1><p>Ambiente di ricerca per la ginnastica artistica GAM e GAF.</p></main>',
})
class App {}

bootstrapApplication(App).catch((error: unknown) => console.error(error));
