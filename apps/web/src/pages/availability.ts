import { Component } from '@angular/core';

@Component({ template: `
  <h1>Dataset</h1>
  <section class="panel"><h2>Catalogo e classificazione</h2><p>Il backend locale non espone ancora il catalogo dei dataset.</p></section>
` })
export class Dataset {}

@Component({ template: `
  <h1>Benchmark</h1>
  <section class="panel">
    <h2>Valutazione preliminare della posa</h2>
    <p>28 novembre 2026 · Windows · CPU · Fixture sintetiche a 640 × 480 · 30 inferenze per fixture.</p>
    <ul class="rows">
      <li>Pose Lite · illustrazione · p50 76,587 ms · p95 88,992 ms</li>
      <li>Pose Full · illustrazione · p50 93,041 ms · p95 120,222 ms</li>
      <li>Holistic Solutions · illustrazione · p50 106,834 ms · p95 145,185 ms</li>
    </ul>
    <p><a href="https://github.com/Gionao/GymVisionAI/blob/fb5a9fea5ea6ea3b02fd5a9769eeeaadcd4a2115/docs/research/POSE_MODEL_EVALUATION.md" target="_blank" rel="noopener noreferrer">Rapporto con protocollo e risultati</a></p>
    <p>GPU per inferenza pose e accuratezza ginnica: non misurato.</p>
  </section>
` })
export class Benchmark {}
