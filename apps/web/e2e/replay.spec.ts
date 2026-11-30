import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';
import { expect, test } from '@playwright/test';

test('replays indexed VFR frames and downloads a privacy-filtered export', async ({ page, request }, info) => {
  test.setTimeout(85_000);
  const python = process.env['GYMVISION_POSE_PYTHON'];
  if (!python) throw new Error('GYMVISION_POSE_PYTHON must point to the dedicated test interpreter');
  const root = resolve(import.meta.dirname, '../../..');
  const fixture = info.outputPath('replay.mov');
  execFileSync(python, ['-c', 'from pathlib import Path; from sys import argv; from pose_tracking.test_pose_tracking import make_video; make_video(Path(argv[1]))', fixture], { cwd: root });
  const athlete = await request.post('/api/v1/athletes', {
    data: { pseudonym: 'Fixture replay ' + Date.now(), adult_test: true },
  });
  expect(athlete.status()).toBe(201);
  const { id: athleteId } = await athlete.json();
  const consent = await request.post(`/api/v1/athletes/${athleteId}/consents`, { data: { granted: true } });
  expect(consent.status()).toBe(201);
  const fs = await import('node:fs/promises');
  const uploaded = await request.post('/api/v1/videos', {
    params: { athlete_id: athleteId, filename: 'replay.mov' },
    headers: { 'Content-Type': 'application/octet-stream' },
    data: await fs.readFile(fixture),
  });
  expect(uploaded.status()).toBe(201);
  const { id: videoId } = await uploaded.json();
  const queued = await request.post('/api/v1/analyses', { data: { video_id: videoId, max_edge: 320 } });
  expect(queued.status()).toBe(202);
  const { id: jobId } = await queued.json();
  execFileSync(python, ['-m', 'gymvision_api.worker', '--once'], { cwd: root, timeout: 45000 });
  const result = await request.get(`/api/v1/analyses/${jobId}/results`);
  expect((await result.json()).job.state).toBe('completed');

  await page.goto(`/archivio?analisi=${jobId}`);
  await page.getByRole('link', { name: 'Apri player ed esportazioni' }).click();
  await expect(page.getByText('Fotogramma 1 / 7')).toBeVisible({ timeout: 15000 });
  await page.getByRole('button', { name: 'Frame successivo' }).click();
  await expect(page.getByText('1100 · 1.100000 s')).toBeVisible();
  const still = page.getByRole('img', { name: 'Fotogramma indicizzato', exact: true });
  await expect.poll(() => still.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(320);
  await page.getByRole('button', { name: 'Frame precedente' }).click();
  await expect(page.getByText('1000 · 1.000000 s')).toBeVisible();
  await expect.poll(() => still.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(320);
  await page.getByText('Zoom, posizione e overlay', { exact: true }).click();
  const canvas = page.locator('canvas');
  await expect.poll(() => canvas.evaluate(element => {
    const context = element.getContext('2d')!;
    return context.getImageData(0, 0, element.width, element.height).data.some(value => value > 0);
  })).toBe(true);
  const originalOverlay = await canvas.evaluate(element => element.toDataURL());
  await page.getByRole('checkbox', { name: 'Scheletro', exact: true }).uncheck();
  await expect.poll(() => canvas.evaluate(element => element.toDataURL())).not.toBe(originalOverlay);
  await expect(page.getByRole('checkbox', { name: 'Punti', exact: true })).toBeChecked();
  await page.getByRole('combobox', { name: 'Velocità' }).selectOption('0.25');
  await page.getByRole('button', { name: 'Riproduci' }).click();
  await expect(page.getByRole('button', { name: 'Pausa' })).toBeVisible();
  await page.getByRole('button', { name: 'Pausa' }).click();
  await page.getByRole('button', { name: 'Affianca' }).click();
  await page.getByRole('slider', { name: 'Timeline per fotogramma' }).focus();
  await page.keyboard.press('End');
  await expect(page.getByText('2200 · 2.200000 s')).toBeVisible();
  await page.getByRole('button', { name: 'Frame precedente' }).click();
  await expect(page.getByRole('img', { name: 'Fotogramma elaborato indicizzato' })).toBeVisible();
  await page.getByRole('textbox', { name: 'Annotazione temporanea' }).fill('Nota sintetica');
  await page.getByRole('button', { name: 'Marca fotogramma' }).click();
  await expect(page.getByText('Nota sintetica')).toBeVisible();

  await expect(page.getByRole('checkbox', { name: 'Includi landmark facciali nei dati' })).not.toBeChecked();
  const transfer = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Scarica ZIP selezionato' }).click();
  const download = await transfer;
  expect(download.suggestedFilename()).toMatch(/\.zip$/);
  expect(await download.failure()).toBeNull();
});
