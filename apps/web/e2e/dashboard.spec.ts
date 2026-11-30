import { execFileSync } from 'node:child_process';
import { test, expect } from '@playwright/test';

test('uses local services and exposes accessible navigation on a narrow viewport', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/');
  await expect(page.getByText('CPU verificata', { exact: true })).toBeVisible();
  await expect(page.getByText('Pronto', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Analisi recenti' })).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Vai al contenuto' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('main')).toBeFocused();
  await page.getByRole('button', { name: 'Tema scuro' }).click();
  await page.getByRole('link', { name: 'Dataset' }).click();
  await expect(page.getByRole('heading', { name: 'Versioni registrate' })).toBeVisible();
  await page.getByRole('link', { name: 'Benchmark' }).click();
  await expect(page.getByText('Non misurata', { exact: true }).first()).toBeVisible();
  await page.getByRole('link', { name: 'Impostazioni' }).click();
  await expect(page.getByText('PostgreSQL raggiungibile.')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Tema scuro' })).toHaveAttribute('aria-pressed', 'true');
});

test('uploads a synthetic MP4, cancels the queued job and reads its archive entry', async ({ page, request }, info) => {
  const athlete = await request.post('/api/v1/athletes', {
    data: { pseudonym: 'Fixture browser ' + Date.now(), adult_test: true },
  });
  expect(athlete.status()).toBe(201);
  const entry = await athlete.json() as { id: string; pseudonym: string };
  const consent = await request.post(`/api/v1/athletes/${entry.id}/consents`, { data: { granted: true } });
  expect(consent.status()).toBe(201);
  const file = info.outputPath('fixture.mp4');
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=10',
    '-t', '1', '-c:v', 'libx264', file]);
  await page.goto('/nuova-analisi');
  await page.getByLabel('Filmato MP4 o MOV').setInputFiles(file);
  await page.getByLabel('Atleta di test').selectOption(entry.id);
  await page.getByLabel('Modello').selectOption('mediapipe-pose-lite');
  await page.getByLabel('Attrezzo (metadato facoltativo)').fill('Trave');
  await page.getByRole('button', { name: 'Avvia analisi' }).click();
  await expect(page.getByText('In coda', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Annulla analisi' }).click();
  await expect(page.getByText('Annullata', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Archivio' }).click();
  const analyses = page.getByRole('heading', { name: 'Analisi', exact: true }).locator('..');
  await analyses.getByRole('link').first().click();
  await expect(page.getByRole('heading', { name: 'Risultato dell’analisi' })).toBeVisible();
  await expect(page.getByText('Nessun artefatto disponibile.')).toBeVisible();
  const downloadEvent = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Scarica filmato' }).first().click();
  expect(await (await downloadEvent).failure()).toBeNull();
});

test('uses the real local capture service for preview, recording and CPU pose', async ({ page }) => {
  await page.goto('/live');
  try {
    await page.getByRole('combobox', { name: 'Sorgente', exact: true }).selectOption('synthetic');
    await page.getByRole('button', { name: 'Avvia sorgente' }).click();
    await expect(page.getByAltText('Ultimo fotogramma della camera', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Registra', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Ferma registrazione' })).toBeVisible();
    await page.getByRole('button', { name: 'Avvia inferenza' }).click();
    await expect(page.getByAltText('Ultimo fotogramma con overlay di posa')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/^[1-9][\d,]* FPS$/).first()).toBeVisible();
    await page.getByRole('button', { name: 'Ferma registrazione' }).click();
    await expect(page.getByRole('button', { name: 'Registra', exact: true })).toBeVisible();
  } finally {
    const stopped = await page.request.post('/capture-control/stop', { timeout: 3000 });
    expect(stopped.status()).toBe(200);
  }
  await expect(page.getByText('Nessun fotogramma disponibile.')).toBeVisible();
});

test('rejects foreign origins at the web proxy and shows a service error', async ({ page, request }) => {
  const headers = { Origin: 'https://outside.invalid', 'Sec-Fetch-Site': 'cross-site' };
  const videos = await request.get('/api/v1/videos', { headers });
  expect(videos.status()).toBe(403);
  expect((await request.get('/api/v1/capture-sessions', { headers })).status()).toBe(403);
  expect((await request.get('/capture-control/preview', { headers })).status()).toBe(403);
  expect((await request.post('/capture-control/source', { headers, data: { source: 'synthetic' } })).status()).toBe(403);
  const statusPath = '**/capture-control/status';
  await page.route(statusPath, () => {});
  await page.goto('/live');
  const offline = page.getByRole('alert').filter({ hasText: 'Servizio live non raggiungibile' });
  await expect(offline).toBeVisible({ timeout: 8000 });
  await page.unroute(statusPath);
  await expect(offline).toHaveCount(0);
  await expect(page.getByRole('combobox', { name: 'Sorgente', exact: true })).toBeEnabled();
});
