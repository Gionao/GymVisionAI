export function rational(value: string): number {
  const [numerator, denominator = '1'] = value.split('/');
  return Number(numerator) / Number(denominator);
}

export function frameAt(times: readonly number[], timestamp: number, tolerance = 0): number {
  let left = 0;
  let right = times.length;
  while (left < right) {
    const middle = Math.floor((left + right) / 2);
    if (times[middle] <= timestamp + tolerance) left = middle + 1;
    else right = middle;
  }
  return Math.max(0, left - 1);
}

export function containedRect(width: number, height: number, sourceWidth: number, sourceHeight: number) {
  const scale = Math.min(width / sourceWidth, height / sourceHeight);
  const w = sourceWidth * scale;
  const h = sourceHeight * scale;
  return { x: (width - w) / 2, y: (height - h) / 2, w, h };
}
