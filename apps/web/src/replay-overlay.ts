import type { Point, PoseFrame, Replay } from './replay-api';
import { containedRect } from './replay-timing';

export const layers = {
  skeleton: 'Scheletro', points: 'Punti', face: 'Viso', hands: 'Mani', feet: 'Piedi',
  bbox: 'Riquadro', confidence: 'Confidenza', track: 'ID tracking', quality: 'Qualità',
};
export type Layer = keyof typeof layers;
export const defaults: Record<Layer, boolean> = {
  skeleton: true, points: true, face: false, hands: false, feet: true,
  bbox: true, confidence: false, track: true, quality: true,
};

function allowed(point: Point, options: Record<Layer, boolean>) {
  if (point.state !== 'observed') return false;
  const { group, name } = point;
  if (group === 'face' || (group === 'pose' && /nose|eye|ear|mouth/.test(name))) return options.face;
  if (group.endsWith('_hand') || (group === 'pose' && /_(pinky|index|thumb)$/.test(name))) return options.hands;
  if (group === 'pose' && /heel|foot_index/.test(name)) return options.feet;
  return true;
}

export function drawPose(canvas: HTMLCanvasElement, frame: PoseFrame | undefined, replay: Replay, options: Record<Layer, boolean>, original = false) {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.round(canvas.clientWidth * ratio);
  const height = Math.round(canvas.clientHeight * ratio);
  if (!width || !height) return;
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.clearRect(0, 0, width, height);
  if (!frame) return;
  const mapping = replay.mapping;
  const rect = containedRect(width, height, original ? mapping.oriented_width : mapping.proxy_width,
    original ? mapping.oriented_height : mapping.proxy_height);
  const locate = (x: number, y: number): [number, number] => [rect.x + x * rect.w, rect.y + y * rect.h];
  const visible = new Map<string, [number, number]>();
  ctx.save();
  ctx.beginPath();
  ctx.rect(rect.x, rect.y, rect.w, rect.h);
  ctx.clip();
  ctx.lineWidth = 1.5 * ratio;
  ctx.font = `${12 * ratio}px system-ui`;
  for (const point of frame.landmarks) {
    const x = point.smoothed_x ?? point.x;
    const y = point.smoothed_y ?? point.y;
    if (!allowed(point, options) || x === null || y === null || x < 0 || x > 1 || y < 0 || y > 1) continue;
    const center = locate(x, y);
    visible.set(`${point.group}:${point.index}`, center);
    if (options.points) {
      ctx.beginPath();
      ctx.fillStyle = '#ffe678';
      ctx.arc(...center, 2.3 * ratio, 0, 2 * Math.PI);
      ctx.fill();
    }
    if (options.confidence && point.visibility !== null) {
      ctx.fillStyle = 'white';
      ctx.fillText(point.visibility.toFixed(2), ...center);
    }
  }
  if (options.skeleton) {
    ctx.strokeStyle = '#58edc9';
    ctx.beginPath();
    for (const { group, connections } of replay.topology) {
      for (const [a, b] of connections) {
        const first = visible.get(`${group}:${a}`);
        const second = visible.get(`${group}:${b}`);
        if (first && second) { ctx.moveTo(...first); ctx.lineTo(...second); }
      }
    }
    ctx.stroke();
  }
  if (options.bbox && frame.bbox) {
    const { left, top, right, bottom } = frame.bbox;
    ctx.strokeStyle = '#c0ff9a';
    ctx.strokeRect(...locate(left, top), (right - left) * rect.w, (bottom - top) * rect.h);
  }
  if (options.track || options.quality) {
    const track = frame.track_id ? `ID ${frame.track_id.slice(0, 8)}` : 'ID assente';
    const quality = frame.quality.filter(signal => signal.code !== 'laplacian_variance').length;
    ctx.fillStyle = 'white';
    ctx.fillText([options.track ? track : '', options.quality ? `Segnali qualità: ${quality}` : ''].filter(Boolean).join(' · '),
      rect.x + 8 * ratio, rect.y + 18 * ratio);
  }
  ctx.restore();
}
