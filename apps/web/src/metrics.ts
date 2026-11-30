export function measured(value: number | null | undefined, unit = ''): string {
  return value == null ? 'Non misurato' : `${new Intl.NumberFormat('it-IT', { maximumFractionDigits: 1 }).format(value)}${unit ? ' ' + unit : ''}`;
}

export interface CounterSample { identity: string; count: number; timeMs: number }

export function counterRate(previous: CounterSample | null, current: CounterSample): number | null {
  if (!previous || previous.identity !== current.identity || current.count < previous.count || current.timeMs <= previous.timeMs) {
    return null;
  }
  return (current.count - previous.count) * 1000 / (current.timeMs - previous.timeMs);
}
