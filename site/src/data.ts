import { FMT } from "./format";

const cache = new Map<string, Promise<any>>();

/** A published data file of one format; `format` "" is for the files shared by all of them. */
export function load<T = any>(file: string, format = FMT): Promise<T> {
  const name = format ? `${format}/${file}` : file;
  if (!cache.has(name)) {
    const p = fetch(`./data/${name}`).then((r) => {
      if (!r.ok) throw new Error(`Could not load ${name} (${r.status})`);
      return r.json();
    });
    p.catch(() => cache.delete(name));
    cache.set(name, p);
  }
  return cache.get(name)!;
}

export interface Player { id: string; name: string; bat?: number; bowl?: number }
export interface Meta {
  dims: { phase: string[]; style: string[]; hand: string[]; wickets: string[]; context: string[]; seasons: string[]; venues: string[] };
  players: Player[];
  format: string; label: string; cases: number[]; first_date: string;
  deff: { bat: number[]; bowl: number[] };
  coverage: { bowlers: number; bowlers_known: number; balls_share_known: number };
  matches: number; balls: number; last_date: string; min_balls: number;
}
// Player and league rows: [phase, style|hand, wickets, context, seasonBand, balls, runs, runs2, outs|wkts, dots, boundaries]
export type Row = number[];
export interface PlayerFile { r: Row[]; v: Row[] } // v: [venue, seasonBand, balls, runs, runs2, outs|wkts, dots, boundaries]

export interface Totals { balls: number; runs: number; runs2: number; outs: number; dots: number; bnd: number }

export function sum(rows: Row[], from: number): Totals {
  const t: Totals = { balls: 0, runs: 0, runs2: 0, outs: 0, dots: 0, bnd: 0 };
  for (const r of rows) {
    t.balls += r[from]; t.runs += r[from + 1]; t.runs2 += r[from + 2];
    t.outs += r[from + 3]; t.dots += r[from + 4]; t.bnd += r[from + 5];
  }
  return t;
}

export function minus(a: Totals, b: Totals): Totals {
  return { balls: a.balls - b.balls, runs: a.runs - b.runs, runs2: a.runs2 - b.runs2, outs: a.outs - b.outs, dots: a.dots - b.dots, bnd: a.bnd - b.bnd };
}
