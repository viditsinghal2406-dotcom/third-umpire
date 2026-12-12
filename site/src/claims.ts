// What each claim says about one player, built from player_claims.json.
import { count } from "./plain";
import type { Label } from "./stats";

export interface Test { v: Label; opp: boolean; est: number; lo: number; hi: number; [extra: string]: any }
export interface PlayerClaims {
  players: Record<string, Record<string, any>>;
  names: Record<string, [string, string | null]>;
  min: Record<string, number>;
  tested: Record<string, [number, number, number]>;
  styles: string[];
  meaningful: Record<string, number>;
}

/** One call from several measures of the same claim: the strongest support wins; "myth" needs no open measure. */
export function combine(tests: (Test | null | undefined)[]): Label {
  const seen = tests.map((t) => t?.v);
  for (const v of ["strong", "some", "cant_tell", "myth"] as Label[]) if (seen.includes(v)) return v;
  return "not_enough";
}

export interface SearchPlayer { id: string; name: string; short: string }

/** Everyone in any format: {id: [short name, full name, {format: balls batted and bowled}]}. */
export type PlayerIndex = Record<string, [string, string | null, Record<string, number>]>;

export const COLUMN: Record<string, string> = { ipl: "IPL", t20i: "T20I", odi: "ODI", test: "Test" };

/** Players of the format on screen come first, busiest first; then everyone else, busiest first. */
export function searchList(index: PlayerIndex, fmt: string): SearchPlayer[] {
  const rank = Object.entries(index).map(([id, [short, full, balls]]) => ({
    id, short, name: full && full !== short ? `${full} (${short})` : short,
    here: balls[fmt] ?? -1, all: Object.values(balls).reduce((s, v) => s + v, 0),
  })).sort((a, b) => b.here - a.here || b.all - a.all);
  // two different players can share a name: say where each of them played
  const seen = new Map<string, number>();
  for (const p of rank) seen.set(p.name, (seen.get(p.name) ?? 0) + 1);
  return rank.map(({ id, short, name }) => ({ id, short, name: seen.get(name)! > 1 ? `${name}, ${Object.keys(index[id][2]).map((f) => COLUMN[f]).join("/")} player` : name }));
}

/** An exact name gives that player alone; otherwise everyone whose name has every word typed, busiest first. */
export function findPlayers(list: SearchPlayer[], query: string): SearchPlayer[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const exact = list.filter((p) => p.name.toLowerCase() === q || p.short.toLowerCase() === q);
  if (exact.length) return exact;
  const words = q.split(/\s+/);
  return list.filter((p) => words.every((w) => p.name.toLowerCase().includes(w)));
}

const times = (x: number) => `${Math.exp(x).toFixed(2)}×`;
const num = (x: number, d = 1) => x.toFixed(d);
const slowerBy = (est: number) => {
  const change = Math.round(100 * Math.expm1(-est));
  return change === 0 ? "level" : `${Math.abs(change)}% ${change < 0 ? "slower" : "quicker"}`;
};
// label for a slowing estimate, on the same footing as the sentence beside it
const slowerPct = (x: number) => `${Math.round(-100 * Math.expm1(-x))}%`;

export interface Measure { title: string; v: Label; text: string; chart?: { est: number; lo: number; hi: number; axis: string; fmt: (x: number) => string; bar: string } }
export interface Reading { v: Label; why: string; measures: Measure[]; na?: string; opp?: boolean }

const untested = (why: string, measures: Measure[] = []): Reading => ({ v: "not_enough", why, measures });
// someone who never batted (or bowled) is not a small sample: the claim is simply not about them
const absent = (name: string, verb: "batted" | "bowled"): Reading =>
  ({ ...untested(`${name} has not ${verb} in this data, so this claim does not apply.`), na: `Has not ${verb}` });

function summary(v: Label, opp: boolean, name: string): string {
  if (v === "strong") return `For ${name} the data back the claim, by a margin that matters.`;
  if (v === "some") return `For ${name} the data back the claim, though the effect may be small.`;
  if (opp) return `For ${name} the data point clearly the other way.`;
  if (v === "myth") return `For ${name} an effect big enough to matter is outside the likely range.`;
  return `For ${name} this could go either way: the data neither confirm nor rule it out.`;
}

const reading = (name: string, measures: Measure[], tests: (Test | undefined)[]): Reading => {
  const v = combine(tests);
  const opp = v === "myth" && tests.some((t) => t?.opp);
  return { v, why: summary(v, opp, name), measures, opp };
};

// "Left-arm spin" covers both kinds; every other type is one group
export const LEFT_ARM = "Left-arm spin";
const GROUPS: Record<string, string[]> = { [LEFT_ARM]: ["LA orthodox", "LA wrist"] };
const SPOKEN: Record<string, string> = {
  [LEFT_ARM]: "left-arm spin", "RA pace": "right-arm pace", "RA medium": "right-arm medium pace",
  "LA pace": "left-arm pace", Offbreak: "off spin", Legbreak: "leg spin",
};
const KIND: Record<string, string> = { "LA orthodox": "left-arm orthodox", "LA wrist": "left-arm wrist spin" };

export const bowlingTypes = (styles: string[]) => [LEFT_ARM, ...styles.filter((s) => !GROUPS[LEFT_ARM].includes(s))];
export const matchupClaim = (type: string) => `\u201cHe can\u2019t play ${SPOKEN[type] ?? type}.\u201d`;

/** The call follows the case file: it is about getting out. Scoring is reported next to it, not mixed in. */
export function matchup(name: string, c: any, min: PlayerClaims["min"], type: string): Reading {
  if (!c) return absent(name, "batted");
  const kinds = GROUPS[type] ?? [type];
  const rows = kinds.map((k) => [k, c?.styles?.[k]] as const).filter(([, r]) => r);
  const spoken = SPOKEN[type] ?? type;
  if (!rows.length) {
    if (c.D < min.d || c.balls < min.balls)
      return untested(`Testing this needs ${min.d} dismissals and ${min.balls} balls against bowlers of known style. ${name} has ${c.D} and ${c.balls}.`);
    return untested(`${name} has not faced ${spoken} in this data.`);
  }
  const tested = rows.filter(([, r]) => r.out);
  if (!tested.length)
    return untested(`${name} has faced ${rows.map(([k, r]) => `${count(r.balls, "ball", "balls")} of ${KIND[k] ?? spoken}`).join(" and ")}. It takes ${min.matchup_expected ? `about ${min.matchup_expected} expected dismissals` : `${min.style_balls} balls`} against one kind to say anything.`);
  const measures: Measure[] = [];
  for (const [k, row] of tested) {
    const kind = KIND[k] ?? spoken;
    const label = GROUPS[type] ? `, ${kind}` : "";
    measures.push({
      title: `Getting out${label}`, v: row.out.v,
      text: `Out ${count(row.d, "time", "times")} in ${count(row.balls, "ball", "balls")} of ${kind}. Given how often this batter gets out overall, about ${num(row.exp)} of those dismissals would be expected against it.`,
      chart: { est: row.out.est, lo: row.out.lo, hi: row.out.hi, fmt: times, axis: "odds of being out to it, against expected", bar: "matchup_out" },
    });
    if (row.sr) measures.push({
      title: `Scoring${label}`, v: row.sr.v,
      text: `Scoring against ${kind} is ${slowerBy(row.sr.est)} than this batter's own level against other bowling.`,
      chart: { est: row.sr.est, lo: row.sr.lo, hi: row.sr.hi, fmt: slowerPct, axis: "percent slower against this type", bar: "matchup_sr" },
    });
  }
  const r = reading(name, measures, tested.map(([, row]) => row.out));
  const thin = rows.filter(([, row]) => !row.out);
  if (thin.some(([, row]) => row.balls >= 20) && r.v === "myth") r.v = "cant_tell", r.opp = false, r.why = summary("cant_tell", false, name);
  r.why = `On getting out, which is what the case file judges: ${r.why}`;
  for (const [k, row] of thin) r.why += ` This rests on one kind only: ${count(row.balls, "ball", "balls")} of ${KIND[k]} ${row.balls === 1 ? "is" : "are"} too few to judge.`;
  const slower = tested.some(([, row]) => row.sr?.v === "strong" || row.sr?.v === "some");
  const quicker = tested.some(([, row]) => row.sr?.opp);
  if (slower) r.why += ` Scoring is a separate question, and there ${name} is clearly slower against it.`;
  else if (quicker) r.why += ` Scoring is a separate question, and there ${name} is clearly quicker against it.`;
  return r;
}

export function nineties(name: string, c: any, min: PlayerClaims["min"]): Reading {
  if (!c) return absent(name, "batted");
  const r: number[] | null = c.in90;
  const record: Measure[] = r ? [{ title: "Record from 90 to 99", v: "not_enough", text: `${count(r[2], "run", "runs")} off ${count(r[0], "ball", "balls")}, out ${count(r[1], "time", "times")}. Not adjusted for when those balls came.` }] : [];
  if (!c.out && !c.sr)
    return untested(`${name} has faced ${count(r?.[0] ?? 0, "ball", "balls")} in the nineties. A test needs ${min.nineties} or more (and, for getting out, about ${min.expected} expected dismissals there), so there is no call.`, record);
  const measures: Measure[] = [];
  if (c.out) measures.push({
    title: "Getting out in the nineties", v: c.out.v,
    text: `Of ${c.out.D} dismissals between 70 and 99, ${c.out.d} came in the nineties. This batter's 70 to 89 record would predict about ${num(c.out.exp)}.`,
    chart: { est: c.out.est, lo: c.out.lo, hi: c.out.hi, fmt: times, axis: "odds of being out in the nineties, against expected", bar: "nineties_out" },
  });
  if (c.sr) measures.push({
    title: "Scoring in the nineties", v: c.sr.v,
    text: `Scoring in the nineties is ${slowerBy(c.sr.est)} than this batter's own 70 to 89 rate, allowing for when the balls came.`,
    chart: { est: c.sr.est, lo: c.sr.lo, hi: c.sr.hi, fmt: slowerPct, axis: "percent slower in the nineties", bar: "nineties_sr" },
  });
  return reading(name, [...measures, ...record], [c.out, c.sr]);
}

export function boundary(name: string, c: any, min: PlayerClaims["min"]): Reading {
  if (!c) return absent(name, "batted");
  const r: Test | null = c.rate;
  if (!r) return untested(`Testing this needs ${min.boundary_balls} balls and ${min.boundary_pairs} balls straight after a boundary. ${name} has ${c?.balls ?? 0} and ${c?.after ?? 0}.`);
  const pts = (x: number) => `${x > 0 ? "+" : ""}${num(100 * x)}`;
  return reading(name, [{
    title: "The ball after a boundary", v: r.v,
    text: `Across ${r.after} balls after a boundary, the chance of another was ${num(Math.abs(100 * r.gap))} points ${r.gap < 0 ? "lower" : "higher"} than after any other ball. Shuffling the order of the same balls gives a gap of ${pts(r.usual)} points by itself, so the part left over is ${pts(r.est)} points.`,
    chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: pts, axis: "extra chance of a boundary, percentage points", bar: "boundary" },
  }], [r]);
}

export function dots(name: string, c: any, min: PlayerClaims["min"]): Reading {
  const long = min.long_dots;
  const sides = [["Batting", "was out", c?.bat], ["Bowling", "took a wicket", c?.bowl]] as const;
  const measures: Measure[] = [];
  const tests: Test[] = [];
  for (const [title, verb, side] of sides) {
    if (!side || !side.after[0]) continue;
    const [balls, w] = side.after;
    const r: Test | null = side.out;
    const times_ = `${count(w, "time", "times")} in ${count(balls, "ball", "balls")}`;
    measures.push({
      title, v: r ? r.v : "not_enough",
      text: `Straight after ${long} or more dot balls of their own, ${name} ${verb} ${times_}.` +
        (r ? ` Of ${r.D} such wickets in all, about ${num(r.exp)} would be expected there if the dots made no difference.` : ` Too few to test.`),
      ...(r ? { chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: times, axis: "odds of a wicket after the dots, against expected", bar: "dots" } } : {}),
    });
    if (r) tests.push(r);
  }
  if (!tests.length)
    return untested(`${long} dot balls in a row is rare enough that ${name} does not have the ${min.dots_expected} expected wickets after one that a test needs. There is no call.`, measures);
  return reading(name, measures, tests);
}

export function death(name: string, c: any, min: PlayerClaims["min"], overs = "16 to 20"): Reading {
  if (!c) return absent(name, "bowled");
  const r: Test | null = c.runs;
  if (!r) return untested(`${name} has bowled ${count(c.balls, "ball", "balls")} in overs ${overs}. It takes ${min.death} to say anything.`);
  return reading(name, [{
    title: `Overs ${overs}`, v: r.v,
    text: `Economy ${num(r.econ, 2)} over ${r.overs} death overs, which is ${num(Math.abs(r.est), 2)} runs an over ${r.est >= 0 ? "better" : "worse"} than expected for those grounds and seasons.`,
    chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: (x) => num(x, 2), axis: "runs an over saved against expected", bar: "death" },
  }], [r]);
}

export function chase(name: string, c: any, min: PlayerClaims["min"]): Reading {
  if (!c) return absent(name, "batted");
  const r: Test | null = c.sr;
  if (!r) return untested(`Testing this needs ${min.chase} balls with the chase slipping and ${min.chase} with it on course. ${name} has ${c.behind} and ${c.ahead}.`);
  return reading(name, [{
    title: "When the required rate climbs", v: r.v,
    text: `When a chase slips, ${name} scores ${slowerBy(r.est)} than others do in the same spot, measured against how the same batter goes when the chase is on course.`,
    chart: { est: r.est, lo: r.lo, hi: r.hi, fmt: slowerPct, axis: "percent slower than others under pressure", bar: "chase" },
  }], [r]);
}

export interface FormatInfo { id: string; label: string; cases: number[] }

/** One claim about one player in one format. Null for the claims that are about the league or a ground. */
export function readClaim(n: number, name: string, player: Record<string, any>, d: PlayerClaims, fmt: FormatInfo, style: string): Reading | null {
  if (!fmt.cases.includes(n)) return { v: "not_enough", why: `This claim does not apply in ${fmt.label}.`, measures: [], na: `Not in ${fmt.label}` };
  if (n === 1) return matchup(name, player["1"], d.min, style);
  if (n === 2) return nineties(name, player["2"], d.min);
  if (n === 3) return boundary(name, player["3"], d.min);
  if (n === 4) return dots(name, player["4"], d.min);
  if (n === 5) return death(name, player["5"], d.min, fmt.id === "odi" ? "41 to 50" : "16 to 20");
  if (n === 6) return chase(name, player["6"], d.min);
  return null;
}
