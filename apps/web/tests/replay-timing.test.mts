import assert from 'node:assert/strict';
import { test } from 'node:test';
import { containedRect, frameAt, rational } from '../src/replay-timing.ts';

test('locates decoded frames on a variable-rate timeline', () => {
  const stamps = [0, 0.04, 0.19, 0.2, 0.47];
  assert.equal(frameAt(stamps, 0), 0);
  assert.equal(frameAt(stamps, 0.038), 0);
  assert.equal(frameAt(stamps, 0.18), 1);
  assert.equal(frameAt(stamps, 0.19), 2);
  assert.equal(frameAt(stamps, 0.9), 4);
  assert.equal(rational('1/1000'), 0.001);
});

test('places oriented coordinates inside a letterboxed or pillarboxed viewport', () => {
  assert.deepEqual(containedRect(960, 540, 640, 480), { x: 120, y: 0, w: 720, h: 540 });
  assert.deepEqual(containedRect(400, 400, 640, 320), { x: 0, y: 100, w: 400, h: 200 });
});
