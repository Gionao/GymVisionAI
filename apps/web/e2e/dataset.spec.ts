import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import { test, expect } from '@playwright/test';

test('classifies a real catalog entry and revokes the dataset version', async ({ page, request }, info) => {
  const athlete = await request.post('/api/v1/athletes', {
    data: { pseudonym: 'Fixture dataset ' + Date.now(), adult_test: true },
  });
  expect(athlete.status()).toBe(201);
  const { id: athleteId } = await athlete.json();
  expect((await request.post(`/api/v1/athletes/${athleteId}/consents`, { data: { granted: true } })).status()).toBe(201);
  const fixture = info.outputPath('dataset.mp4');
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=128x96:rate=8',
    '-t', '1', '-c:v', 'libx264', fixture]);
  const uploaded = await request.post('/api/v1/videos', {
    params: { athlete_id: athleteId, filename: 'dataset.mp4' }, data: await readFile(fixture),
    headers: { 'Content-Type': 'application/octet-stream' },
  });
  expect(uploaded.status()).toBe(201);
  const { id: videoId } = await uploaded.json();
  await page.goto('/dataset');
  await page.getByRole('combobox', { name: 'Filmato', exact: true }).selectOption(videoId);
  await page.getByRole('textbox', { name: 'Attrezzo', exact: true }).fill('Corpo libero');
  await page.getByRole('textbox', { name: 'Elemento annotato' }).fill('Verticale');
  await page.getByRole('combobox', { name: 'Origine', exact: true }).selectOption('synthetic');
  await page.getByRole('button', { name: 'Aggiungi filmato alla versione' }).click();
  const dataset = 'Corpus browser ' + Date.now();
  await page.getByRole('textbox', { name: 'Nome del dataset' }).fill(dataset);
  await page.getByRole('button', { name: 'Registra versione' }).click();
  const row = page.getByText(dataset + ' · v1', { exact: true }).locator('..');
  await expect(row).toContainText('Attiva');
  const manifest = await row.getByRole('link', { name: 'Manifest JSON' }).getAttribute('href');
  expect((await request.get(manifest!)).status()).toBe(200);
  await row.getByRole('button', { name: 'Revoca versione' }).click();
  await expect(row).toContainText('Revocata');
  expect((await request.get(manifest!)).status()).toBe(409);
  await row.getByRole('checkbox').check();
  await row.getByRole('button', { name: 'Registra verifica' }).click();
  await expect(row).toContainText('Verifica delle copie registrata.');
});
