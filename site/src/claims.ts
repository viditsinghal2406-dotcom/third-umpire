// What each claim says about one player, built from player_claims.json.
import type { Label } from "./stats";

export interface Test { v: Label; opp: boolean; est: number; lo: number; hi: number; [extra: string]: any }
export interface PlayerClaims {
  players: Record<string, Record<string, any>>;
  names: Record<string, [string, string | null]>;
  min: Record<string, number>;
  tested: Record<string, [number, number, number]>;
}

/** One call from several measures of the same claim: the strongest support wins; "myth" needs no open measure. */
export function combine(tests: (Test | null | undefined)[]): Label {
  const seen = tests.map((t) => t?.v);
  for (const v of ["strong", "some", "cant_tell", "myth"] as Label[]) if (seen.includes(v)) return v;
  return "not_enough";
}

export interface SearchPlayer { id: string; name: string; short: string }

export function searchList(d: PlayerClaims, balls: Map<string, number>): SearchPlayer[] {
  return Object.entries(d.names)
    .map(([id, [short, full]]) => ({ id, short, name: full && full !== short ? `${full} (${short})` : short }))
    .sort((a, b) => (balls.get(b.id) ?? 0) - (balls.get(a.id) ?? 0));
}

/** Exact name first, then every word of the query somewhere in the name. The list is already busiest-first. */
export function findPlayer(list: SearchPlayer[], query: string): SearchPlayer | undefined {
  const q = query.trim().toLowerCase();
  if (!q) return undefined;
  const words = q.split(/\s+/);
  return list.find((p) => p.name.toLowerCase() === q || p.short.toLowerCase() === q)
    ?? list.find((p) => words.every((w) => p.name.toLowerCase().includes(w)));
}

const times = (x: number) => `${Math.exp(x).toFixed(2)}×`;
const num = (x: number, d = 1) => x.toFixed(d);
const slowerBy = (est: number) => {
  const change = Math.round(100 * Math.expm1(-est));
  return change === 0 ? "level" : `${Math.abs(change)}% ${change < 0 ? "slower" : "quicker"}`;
};
const per = (w: number, n: number) => (n ? `${num((100 * w) / n)}%` : "none");

export interface Measure { title: string; v: Label; text: string; chart?: { est: number; lo: number; hi: number; axis: string; fmt: (x: number) => string } }
export interface Reading { v: Label; why: string; measures: Measure[] }

const untested = (why: string, measures: Measure[] = []): Reading => ({ v: "not_enough", why, measures });

function summary(v: Label, opp: boolean, name: string): string {
  if (v === "strong") return `For ${name} the claim holds, by a margin that matters.`;
  if (v === "some") return `For ${name} the claim holds, though the effect may be small.`;
  if (opp) return `For ${name} the data point clearly the other way.`;
  if (v === "myth") return `For ${name} an effect big enough to matter is ruled out.`;
  return `For ${name} this could go either way: the data neither confirm nor rule it out.`;
}

const reading = (name: string, measures: Measure[], tests: (Test | undefined)[]): Reading => {
  const v = combine(tests);
  const opp = tests.some((t) => t?.opp) && v !== "strong" && v !== "some";
  return { v, why: summary(v, opp, name), measures };
};

export function matchup(name: string, c: any, min: PlayerClaims["min"], style: string): Reading {
  const row = c?.styles?.[style];
  if (!row) {
    if (!c || c.D < min.d || c.balls < min.balls)
      return untested(`Testing this needs ${min.d} dismissals and ${min.balls} balls against bowlers of known style. ${name} has ${c?.D ?? 0} and ${c?.balls ?? 0}.`);
    return untested(`${name} has not faced ${style} bowling in this data.`);
  }
  if (!row.out) return untested(`${name} has faced ${row.balls} balls of ${style}. It takes ${min.style_balls} to say anything.`);
  const measures: Measure[] = [{
    title: "Getting out", v: row.out.v,
    text: `Out ${row.d} times in ${row.balls} balls of ${style}. An average batter in the same situations would be out about ${num(row.exp)} times.`,
    chart: { est: row.out.est, lo: row.out.lo, hi: row.out.hi, fmt: times, axis: "odds of being out to it, against expected" },
  }];
  if (row.sr) measures.push({
    title: "Scoring", v: row.sr.v,
    text: `Scoring against ${style} is ${slowerBy(row.sr.est)} than this batter's own level against other bowling.`,
    chart: { est: row.sr.est, lo: row.sr.lo, hi: row.sr.hi, fmt: (x) => `${Math.round(100 * Math.expm1(x))}%`, axis: "further right: slower against this type" },
  });
  const r = reading(name, measures, [row.out, row.sr]);
  // "can't play it" can be true of the scoring and not of the wickets, so say which
  const holds = (t?: Test) => t?.v === "strong" || t?.v === "some";
  if (holds(row.sr) && !holds(row.out)) r.why += " That rests on slower scoring, not on getting out more often.";
  if (holds(row.out) && !holds(row.sr)) r.why += " That rests on getting out more often, not on slower scoring.";
  return r;
}

export function nineties(name: string, c: any, min: PlayerClaims["min"]): Reading {
  const line = (title: string, r: number[] | undefined): Measure[] => r ? [{
    title, v: "not_enough", text: `${r[2]} runs off ${r[0]} balls (strike rate ${num((100 * r[2]) / r[0], 0)}), out ${r[1]} ${r[1] === 1 ? "time" : "times"}.`,
  }] : [];
  const faced = c?.in90?.[0] ?? 0;
  return untested(
    `${name} has faced ${faced} balls in the nineties. A fair test needs at least ${min.nineties}, and no batter in this data has that many, so the record is shown without a call.`,
    [...line("Batting on 90 to 99", c?.in90), ...line("Batting on 70 to 89", c?.before)],
  );
}

export function boundary(name: string, c: any, min: PlayerClaims["min"]): Reading {
  const r: Test | null = c?.rate;
  if (!r) return untested(`Testing this needs ${min.boundary_balls} balls and ${min.boundary_pairs} balls straight after a boundary. ${name} has ${c?.balls ?? 0} and ${c?.after ?? 0}.`);
  const pts = (x: number) => `${x > 0 ? "+" : ""}${num(100 * x)}`;
  return reading(name, [{
    title: "The ball after a boundary", v: r.v,
    text: `Across ${r.after} balls after a boundary, another one was ${pts(r.gap)} points more likely than after other shots. Shuffling the order of the same balls gives ${pts(r.usual)} by itself, so the part left over is ${pts(r.est)} points.`,
    chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: pts, axis: "extra chance of a boundary, percentage points" },
  }], [r]);
}

export function dots(name: string, c: any): Reading {
  const line = (title: string, verb: string, r: { after: number[]; all: number[] } | undefined): Measure[] => r ? [{
    title, v: "not_enough",
    text: `Straight after six or more dot balls, ${verb} ${r.after[1]} times in ${r.after[0]} balls (${per(r.after[1], r.after[0])}). Over all balls the figure is ${per(r.all[1], r.all[0])}.`,
  }] : [];
  return untested(
    `Six dots in a row is rare, so one player never builds up enough of these balls to test. The record is shown without a call.`,
    [...line("Batting", `${name} was out`, c?.bat), ...line("Bowling", `${name} took a wicket`, c?.bowl)],
  );
}

export function death(name: string, c: any, min: PlayerClaims["min"]): Reading {
  const r: Test | null = c?.runs;
  if (!r) return untested(c ? `${name} has bowled ${c.balls} balls in overs 16 to 20. It takes ${min.death} to say anything.` : `This is a claim about bowlers, and ${name} has not bowled in this data.`);
  return reading(name, [{
    title: "Overs 16 to 20", v: r.v,
    text: `Economy ${num(r.econ, 2)} over ${r.overs} death overs, which is ${num(Math.abs(r.est), 2)} runs an over ${r.est >= 0 ? "better" : "worse"} than expected for those grounds and seasons.`,
    chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: (x) => num(x, 2), axis: "runs an over saved against expected" },
  }], [r]);
}

export function chase(name: string, c: any, min: PlayerClaims["min"]): Reading {
  const r: Test | null = c?.sr;
  if (!r) return untested(c ? `Testing this needs ${min.chase} balls with the chase slipping and ${min.chase} with it on course. ${name} has ${c.behind} and ${c.ahead}.` : `This is a claim about batters, and ${name} has not batted in this data.`);
  return reading(name, [{
    title: "When the required rate climbs", v: r.v,
    text: `When a chase slips, ${name} scores ${slowerBy(r.est)} than others do in the same spot, measured against how the same batter goes when the chase is on course.`,
    chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: (x) => `${Math.round(100 * Math.expm1(x))}%`, axis: "further right: slows down more under pressure" },
  }], [r]);
}
