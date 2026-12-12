// Small statistics the page computes live. Heavy lifting happens in the Python pipeline.
export type Label = "strong" | "some" | "myth" | "cant_tell" | "not_enough";

export const LABEL_TEXT: Record<Label, string> = {
  strong: "Strong evidence",
  some: "Some evidence",
  myth: "Looks like a myth",
  cant_tell: "Can't tell from this",
  not_enough: "Not enough balls to say",
};

export function wilson(k: number, n: number, z = 1.959964): [number, number] {
  if (n === 0) return [0, 1];
  const p = k / n;
  const d = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / d;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / d;
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}

/** Mean per ball with a normal interval, from count, sum and sum of squares. */
export function meanInterval(n: number, sum: number, sumSq: number, z = 1.959964): [number, number, number] {
  if (n < 2) return [n ? sum / n : 0, 0, 6];
  const m = sum / n;
  const variance = Math.max(0, (sumSq - n * m * m) / (n - 1));
  const half = z * Math.sqrt(variance / n);
  return [m, Math.max(0, m - half), m + half];
}

/** Same rule as pipeline/stats.py verdict(). est/lo/hi are effects where 0 means no effect. */
export function verdict(est: number, lo: number, hi: number, n: number, minN: number,
  meaningful: number, significant: boolean): Label {
  void est;
  if (n < minN) return "not_enough";
  if (significant && lo * hi > 0) return Math.min(Math.abs(lo), Math.abs(hi)) >= meaningful ? "strong" : "some";
  if (lo > -meaningful && hi < meaningful) return "myth";
  return "cant_tell";
}

export function benjaminiHochberg(p: number[], q = 0.1): boolean[] {
  const order = p.map((_, i) => i).sort((a, b) => p[a] - p[b]);
  let cut = 0;
  order.forEach((i, r) => { if (p[i] <= (q * (r + 1)) / p.length) cut = r + 1; });
  const out = p.map(() => false);
  order.slice(0, cut).forEach((i) => (out[i] = true));
  return out;
}

export function mulberry32(seed: number): () => number {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
