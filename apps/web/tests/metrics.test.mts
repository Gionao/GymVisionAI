import assert from 'node:assert/strict';
import { test } from 'node:test';
import { counterRate, measured } from '../src/metrics.ts';

test('preserves zero readings and labels absent measurements', () => {
  assert.equal(measured(null, 'FPS'), 'Non misurato');
  assert.equal(measured(0, 'FPS'), '0 FPS');
  assert.equal(measured(11.25, 'ms'), '11,3 ms');
});

test('computes observed rate from consecutive samples of the same source', () => {
  const first = { identity: 'source', count: 4, timeMs: 1000 };
  assert.equal(counterRate(first, { ...first, count: 7, timeMs: 1500 }), 6);
  assert.equal(counterRate(first, { ...first, timeMs: 1500 }), 0);
});

test('does not compute a rate across a reset or without an interval', () => {
  const first = { identity: 'source', count: 4, timeMs: 1000 };
  assert.equal(counterRate(null, first), null);
  assert.equal(counterRate(first, first), null);
  assert.equal(counterRate(first, { ...first, count: 1, timeMs: 1500 }), null);
  assert.equal(counterRate(first, { ...first, identity: 'new', timeMs: 1500 }), null);
});
