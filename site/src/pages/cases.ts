import { load, type Meta } from "../data";
import { FMT, IPL, LABEL } from "../format";
import { LABEL_TEXT, meanInterval, mulberry32, wilson, type Label } from "../stats";
import { caseAnswer, caseMeaning, count, say } from "../plain";
import { commas, decision, el, esc, intervals, lines, manhattan, num, pct, picker, reducedMotion, select, tag } from "../ui";

const FILES = ["h1_matchups", "h2_nineties", "h3_boundary_clustering", "h4_dot_pressure", "h5_death_overs", "h6_chasing", "h7_impact_player", "h8_toss_venue"];
const get = (n: number) => load<any>(`${FILES[n - 1]}.json`);
const times = (lor: number) => `${Math.exp(lor).toFixed(2)}×`;
const signed = (x: number, d = 1) => `${x > 0 ? "+" : ""}${x.toFixed(d)}`;
const change = (logRatio: number) => `${signed(100 * Math.expm1(logRatio), 0)}%`;
export const CLAIMS = [
  "“He can’t play left-arm spin.”",
  "“Batters choke in the nineties.”",
  "“One boundary brings another.”",
  "“Dot balls build pressure.”",
  "“Some bowlers own the death overs.”",
  "“Some chasers freeze when the rate climbs.”",
  "“Scores jumped after the Impact Player rule.”",
  "“You chase at that ground.”",
];

interface Summary { claim: string; verdict: Label; line: string }

export async function summaries(cases: number[]): Promise<(Summary & { n: number })[]> {
  const d = await Promise.all(cases.map(get));
  return d.map((x, i) => ({ n: cases[i], claim: CLAIMS[cases[i] - 1], ...headline(cases[i], x) }));
}


/** One decision per case file, built from the numbers so the words cannot drift from the data. */
function headline(n: number, d: any): { verdict: Label; line: string } {
  if (n === 1) {
    const found = (d.summary.strong ?? 0) + (d.summary.some ?? 0);
    const scoring = (d.summary_scoring.strong ?? 0) + (d.summary_scoring.some ?? 0);
    return { verdict: found ? "some" : "cant_tell", line: `${found} of ${commas(d.testable)} testable batter-and-bowling-type pairs show a dismissal weakness. On scoring, ${scoring} pairs stand out.` };
  }
  if (n === 2) {
    const c = d.comparisons["90s vs 70-89"];
    const rank: Label[] = ["not_enough", "myth", "cant_tell", "some", "strong"];
    const verdict: Label = rank[Math.max(rank.indexOf(c.runs.verdict), rank.indexOf(c.hazard.verdict))];
    return { verdict, line: `In the 90s, scoring is ${num(100 * Math.abs(Math.expm1(c.runs.log_ratio)), 0)}% ${c.runs.log_ratio < 0 ? "slower" : "quicker"} than expected. ${c.hazard.lo > 0 || c.hazard.hi < 0 ? `Getting out is ${num(100 * Math.abs(Math.expm1(c.hazard.log_ratio)), 0)}% ${c.hazard.log_ratio < 0 ? "less" : "more"} likely there.` : `On getting out: ${LABEL_TEXT[c.hazard.verdict as Label].toLowerCase()}.`}` };
  }
  if (n === 3) {
    const extra = `${signed(100 * d.excess, 1)} percentage points against shuffled order`;
    return { verdict: d.verdict, line: d.verdict === "some" ? `Detectable but small: ${extra}.` : d.verdict === "strong" ? `A real run of boundaries: ${extra}.` : `${extra[0].toUpperCase()}${extra.slice(1)}.` };
  }
  if (n === 4) {
    const t = d.bins[3];
    return { verdict: d.verdict, line: `After ${d.top.replace("+", "")} or more dots the odds of a wicket are ${num(t.or, 2)}×${t.lo < 1 && t.hi > 1 ? ", and could easily be 1.00×" : ` (${num(t.lo, 2)} to ${num(t.hi, 2)})`}.` };
  }
  if (n === 5) {
    const best = d.bowlers.filter((b: any) => b.verdict === "strong");
    const any = d.bowlers.some((b: any) => b.verdict === "some");
    return { verdict: best.length ? "strong" : any ? "some" : "cant_tell", line: best.length ? `${best.map((b: any) => b.full).join(", ")} ${best.length === 1 ? "beats" : "beat"} the expected economy by a clear margin.` : any ? "A few bowlers beat expectation." : "No bowler stands clear of expectation." };
  }
  if (n === 6) {
    const out = d.batters.filter((b: any) => b.verdict === "some" || b.verdict === "strong");
    const slower = out.filter((b: any) => b.y < 0).length, quicker = out.length - slower;
    return { verdict: slower ? "some" : "cant_tell", line: slower ? `${slower} of ${d.tests} batters ${slower === 1 ? "is" : "are"} clearly slower than the pack when a chase slips.` : `No batter is clearly slower than the pack when a chase slips.${quicker ? ` ${quicker} ${quicker === 1 ? "is" : "are"} clearly quicker.` : ""}` };
  }
  if (n === 7) {
    const b = d.baselines.first;
    const all = ["linear", "quadratic", "flat"].every((k) => b[k].verdict === "strong" || b[k].verdict === "some");
    return { verdict: all ? "strong" : "some", line: `First-innings scores ran ${num(b.linear.excess, 0)} runs above the old straight-line trend. The data cannot say the rule did it.` };
  }
  return {
    verdict: d.passed_bh ? "some" : "cant_tell",
    line: d.passed_bh ? `${d.passed_bh} of ${d.tests} grounds ${d.passed_bh === 1 ? "differs" : "differ"} by more than luck.`
      : d.venues.every((v: any) => v.p >= 0.05) ? `No ground out of ${d.tests} clears the bar, even before allowing for checking all of them.`
      : `No ground out of ${d.tests} clears the bar once you allow for checking all of them.`,
  };
}

function reveal(root: HTMLElement) {
  if (reducedMotion() || !("IntersectionObserver" in window)) return;
  const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: 0.05 });
  root.querySelectorAll(".step").forEach((s) => { s.classList.add("waiting"); io.observe(s); });
}

const step = (title: string, html: string) => `<section class="step"><h2>${title}</h2>${html}</section>`;
const add = (body: HTMLElement, ...steps: string[]) => body.insertAdjacentHTML("beforeend", steps.join(""));
const $ = <T extends HTMLElement = HTMLElement>(body: HTMLElement, s: string) => body.querySelector<T>(s)!;

export async function casePage(meta: Meta, n: number): Promise<HTMLElement> {
  if (!(n >= 1 && n <= 8)) n = 1;
  if (!meta.cases.includes(n)) {
    return el(`<article class="case"><p class="fileno">Case file ${n}</p><h1>${CLAIMS[n - 1]}</h1>
      <p>This claim does not apply in ${LABEL}. <a href="#/">Back to the case book</a>.</p></article>`);
  }
  const d = await get(n);
  const root = el(`<article class="case"><p class="fileno">Case file ${n} \u00b7 ${LABEL}</p><h1>${CLAIMS[n - 1]}</h1><div></div></article>`);
  const body = root.querySelector<HTMLElement>("div")!;
  const { verdict: v, line } = headline(n, d);
  const why = BUILDERS[n - 1](body, d);
  body.append(decision(v, CLAIMS[n - 1], `${line} ${why}`));
  say(root, `<p><b>${caseMeaning(n, d, v)}</b></p><p>${caseAnswer(n, d)}</p>`);
  const at = meta.cases.indexOf(n), before = meta.cases[at - 1], after = meta.cases[at + 1];
  body.append(el(`<p class="pager">${before ? `<a href="#/case/${before}">Previous case</a>` : "<span></span>"}${after ? `<a href="#/case/${after}">Next case</a>` : `<a href="#/">Back to the case book</a>`}</p>`));
  reveal(root);
  return root;
}

const BUILDERS: ((body: HTMLElement, d: any) => string)[] = [matchups, nineties, hothand, dots, death, chase, impact, toss];

function matchups(body: HTMLElement, d: any): string {
  const batters = Object.values<any>(d.batters).sort((a, b) => b.D - a.D);
  const scorers: { name: string; style: string; r: any }[] = [];
  for (const b of batters) for (const [style, r] of Object.entries<any>(b.styles)) if (r.sr_v === "some" || r.sr_v === "strong") scorers.push({ name: b.name, style, r });
  scorers.sort((a, b) => a.r.sr - b.r.sr);
  add(body,
    step("What counts as a weakness", `<p>A weakness means getting out, or bogging down, more than the situation explains. So first I
      work out what an average batter would do on the same balls: same type of bowling, same phase of the innings, same number of balls already faced${IPL ? "" : ", Asian or other conditions, and early or late in the match"}.
      Then I ask how far this batter is from that, <em>compared with how they do against everything else</em>.</p>`),
    step("Shrinking small records", `<p>Six dismissals against leg spin when four were expected looks like "can't play it". Flip a coin ten
      times and seven heads is nothing special either. So each figure gets <em>shrunk</em>: pulled back toward expected, harder when
      there is less behind it. Pick a batter and watch. The hollow dot is the raw record, the filled one is my estimate. For some bowling types the data show no detectable spread between batters, so every estimate there is pulled all the way to 1.00×: ${Object.keys(d.kappa).filter((s) => d.kappa[s] > 1e6).join(", ")}.</p><div class="pick"></div>`),
    step("Scoring by bowling type", scorers.length ? `<p>Runs arrive every ball, wickets rarely, so there is more to go on. These batter-and-type pairs score
      differently from their own usual level, even after allowing for every pair being checked.</p>
      <table class="plain"><thead><tr><th>Batter</th><th>Against</th><th>Scoring</th><th>Balls</th></tr></thead><tbody>
      ${scorers.map((s) => `<tr><td>${esc(s.name)}</td><td>${s.style}</td><td>${change(s.r.sr)}</td><td>${s.r.balls}</td></tr>`).join("")}</tbody></table>` : `<p>No pair clears the bar on scoring either.</p>`));
  const box = $(body, ".pick");
  const chart = document.createElement("div");
  const show = (b: any) => {
    chart.innerHTML = intervals(Object.entries<any>(b.styles).map(([s, r]) => ({ label: `${s} (${r.d} out)`, est: r.shrunk, lo: r.lo90, hi: r.hi90, alt: r.or })),
      { min: -Math.log(4), max: Math.log(4), zero: 0, fmt: times, axis: "out more often than expected →" }) +
      `<p class="fine">1.00× is exactly as expected. The line is a 90% range for the raw record.</p>`;
  };
  const start = batters.find((b) => b.name === "RG Sharma") ?? batters[0];
  box.append(picker("Batter", batters, start, show), chart);
  show(start);
  return `Even a long career rarely gives enough wickets against one type of bowling to separate a real hole from bad luck. That is not proof the holes don't exist.`;
}

function nineties(body: HTMLElement, d: any): string {
  const bands = Object.keys(d.bands).map(Number).filter((b) => b >= 20 && b <= 90);
  const stat = (b: number) => {
    const x = d.bands[b];
    const [lo, hi] = wilson(x.outs, x.balls);
    return { sr: (100 * x.runs) / x.balls, out: (100 * x.outs) / x.balls, lo: 100 * lo, hi: 100 * hi };
  };
  const c = d.comparisons["90s vs 70-89"];
  add(body,
    step("Who reaches the nineties", `<p>Only batters who are going well ever reach the nineties: ${commas(d.reached["90"])} innings in the data, against ${commas(d.reached["50"])} that reached fifty.
      Compare the nineties with all batting and you are comparing good days with ordinary ones. Comparing with the same innings'
      seventies is rigged too: nobody who reached ninety was out in their seventies. So each band below counts every ball faced while on that score,
      by everyone who got there.</p>`),
    step("Runs and risk, score by score", `<div class="c1"></div><div class="c2"></div>`),
    step("Nineties against 70–89", `<p>For the decision I compare each ball in the nineties with what balls faced on 70–89 predict for the same ${FMT === "odi" ? "ten-over block, innings and wickets down" : FMT === "test" ? "phase, innings and wickets down" : "phase and innings"}.</p>
      <p>Scoring: ${change(c.runs.log_ratio)} (plausibly ${change(c.runs.lo)} to ${change(c.runs.hi)}) ${tag(c.runs.verdict)}</p>
      <p>Getting out: ${change(c.hazard.log_ratio)} (plausibly ${change(c.hazard.lo)} to ${change(c.hazard.hi)}) ${tag(c.hazard.verdict)}</p>
      <p class="fine">${c.outs} dismissals off ${commas(c.balls)} balls.</p>
      <h3>Compare two bands yourself</h3><div class="pick"></div><div class="c3" aria-live="polite"></div>`));
  const names = bands.map((b) => `${b}s`);
  $(body, ".c1").innerHTML = lines(names, [{ name: "Runs per 100 balls", cls: "a", y: bands.map((b) => stat(b).sr) }], "batter's score when the ball was faced");
  $(body, ".c2").innerHTML = lines(names, [{ name: "Dismissals per 100 balls, with 95% range", cls: "b", y: bands.map((b) => stat(b).out), lo: bands.map((b) => stat(b).lo), hi: bands.map((b) => stat(b).hi) }], "batter's score when the ball was faced");
  let a = 70, b = 90;
  const out = $(body, ".c3");
  const draw = () => {
    out.innerHTML = intervals([a, b].map((k) => ({ label: `in the ${k}s`, est: stat(k).out, lo: stat(k).lo, hi: stat(k).hi })), { min: 0, fmt: (x) => num(x, 1), axis: "dismissals per 100 balls" }) +
      `<p class="fine">Strike rate ${num(stat(a).sr, 0)} in the ${a}s, ${num(stat(b).sr, 0)} in the ${b}s. This raw comparison ignores which overs the balls came in.</p>`;
  };
  const opts = bands.map((k) => [String(k), `${k}s`] as [string, string]);
  $(body, ".pick").append(select("This band", opts, "70", (v) => { a = Number(v); draw(); }), select("Against", opts, "90", (v) => { b = Number(v); draw(); }));
  draw();
  return `Nerves, a chase that is already won, keeping the strike: ball-by-ball data cannot tell those apart. I also ran three such comparisons, so treat a lone "some" with care.`;
}

function hothand(body: HTMLElement, d: any): string {
  add(body,
    step("The raw rates", `<p>After a boundary, the same batter's next ball in that over goes for four or six ${pct(d.p_after_boundary)} of the time.
      After anything else, ${pct(d.p_after_other)}.</p>`),
    step("Shuffling the order", `<p>A batter who is set, facing a bowler they like, hits more boundaries all round. Some land next to each other without the first causing anything.
      So I <em>shuffle</em> the order of each batter's balls against each bowler, within the same innings and ${FMT === "test" ? "ten-over stretch" : "phase"}, ${commas(d.reps)} times, and measure the gap in the shuffled cricket. This is a <em>permutation test</em>:
      what would things look like if order did not matter? The shuffled gap averages ${num(100 * d.null_mean, 1)} points. The real one is ${num(100 * d.diff, 1)}.</p><div class="hist"></div>
      <p class="fine">The p-value is ${num(d.p, 3)}: shuffled cricket lands this far out about ${count(Math.round(1000 * d.p), "time", "times")} in 1,000.
      Of ${d.batters_tested} batters checked one by one, ${d.batters_sig} ${d.batters_sig === 1 ? "stands" : "stand"} out on their own.</p>`),
    step("Streaks with no memory", `<p>These overs come from a robot that hits a boundary ${pct(d.base_rate, 0)} of the time and has no memory at all. Look for streaks. You will find some.</p>
      <button type="button" class="again">Bowl six more overs</button><div class="overs" aria-live="polite"></div>`));
  const centres: number[] = d.null_hist.map((_: number, i: number) => (d.null_edges[i] + d.null_edges[i + 1]) / 2);
  const hit = d.diff > d.null_edges[d.null_edges.length - 1] ? centres.length - 1
    : centres.reduce((best, c, i) => (Math.abs(c - d.diff) < Math.abs(centres[best] - d.diff) ? i : best), 0);
  $(body, ".hist").innerHTML = manhattan(d.null_hist, { label: "gap in shuffled data (red bar: where the real gap falls)", highlight: (i) => i === hit, names: centres.map((c) => `${(100 * c).toFixed(2)} points:`) });
  let seed = 4;
  const overs = $(body, ".overs");
  const bowl = () => {
    const r = mulberry32(seed++);
    overs.innerHTML = Array.from({ length: 6 }, () => `<p class="tally">${Array.from({ length: 6 }, () => (r() < d.base_rate ? `<b>${r() < 0.7 ? 4 : 6}</b>` : `<i>·</i>`)).join("")}</p>`).join("");
  };
  $(body, ".again").addEventListener("click", bowl);
  bowl();
  return `The leftover ${num(100 * d.excess, 1)} points (plausibly ${num(100 * d.excess_lo, 1)} to ${num(100 * d.excess_hi, 1)}) ${d.verdict === "strong" ? "is large enough to matter." : d.verdict === "some" ? "is real but small." : d.verdict === "myth" ? "is too small to matter." : "cannot be told apart from shuffled cricket with any confidence."}`;
}

function dots(body: HTMLElement, d: any): string {
  add(body,
    step("Raw wicket rates", `<p>A wicket falls on ${pct(d.base_rate)} of balls. A <em>dot ball</em> is a delivery with no run at all. After the longest runs of them, before any allowance for anything else,
      wickets come <em>${d.bins[3].raw_rate < d.bins[0].raw_rate ? "less" : "more"}</em> often than after a scoring shot.</p><table class="plain"><thead><tr><th>Dots just before</th><th>Balls</th><th>Wicket next ball</th></tr></thead>
      <tbody>${d.bins.map((b: any) => `<tr><td>${b.bin}</td><td>${commas(b.n)}</td><td>${pct(b.raw_rate)}</td></tr>`).join("")}</tbody></table>`),
    step("With other things held fixed", `<p>Dots pile up in quiet overs and against set batters, when wickets are less likely anyway. A <em>logistic regression</em> (a model for yes-or-no outcomes)
      holds steady the over, wickets down, balls the batter has faced, bowling type, both players' records and the ground's scoring level${FMT === "test" ? ", plus how freely runs and wickets came in the rest of that innings" : ""}. What is left is the <em>odds ratio</em>: 1.00× means the streak changes nothing.</p>
      <label class="field wide">Dot balls in a row: <output></output><input type="range" min="1" max="${d.per_streak.length}" value="${Math.ceil(d.per_streak.length / 2)}"></label><div class="c" aria-live="polite"></div>
      <p class="fine">Each extra dot multiplies the odds by ${num(d.trend.or_per_dot, 3)} (${num(d.trend.lo, 3)} to ${num(d.trend.hi, 3)}). Leave out how long the batter has been in and the ${d.top} figure moves from
      ${num(d.bins[3].or, 2)}× to ${num(d.or_6plus_without_batter_control, 2)}×.</p>`));
  const input = $<HTMLInputElement>(body, "input[type=range]"), c = $(body, ".c"), o = $(body, "output");
  const draw = () => {
    const s = d.per_streak[Number(input.value) - 1];
    o.textContent = Number(input.value) === d.per_streak.length ? `${input.value} or more` : input.value;
    c.innerHTML = intervals([{ label: `${commas(s.n)} balls`, est: s.or, lo: s.lo, hi: s.hi }], { min: 0.5, max: 2, zero: 1, fmt: (x) => `${x.toFixed(2)}×`, axis: "odds of a wicket, against no dots" });
  };
  input.addEventListener("input", draw);
  draw();
  const t = d.bins[3], long = d.top.replace("+", "");
  return t.lo > 1 ? `Wickets are likelier after ${long} or more dots, by ${pct(t.or - 1, 0)} in odds (${pct(t.lo - 1, 0)} to ${pct(t.hi - 1, 0)}).`
    : t.hi < 1 ? `Wickets are less likely after ${long} or more dots.`
    : `It could be nothing, or it could raise the odds by up to about ${pct(t.hi - 1, 0)} after ${long} or more.`;
}

function death(body: HTMLElement, d: any): string {
  add(body,
    step("Expected cost per ball", `<p>Overs ${FMT === "odi" ? "41–50" : "16–20"} are the <em>death overs</em>. The same economy can be poor at one ground in one season and excellent at another. So I predict what each
      death-over ball should cost from the ground, season, over, innings and wickets down, and score bowlers on the difference. The league's death economy is ${num(d.league_econ, 2)}.</p>`),
    step("Bowlers against expectation", `<p>Runs per over against expected. Negative is good. ${d.tests} bowlers with ${d.min_balls}+ death balls were checked, and the decision column allows for that.
      The figure in brackets is shrunk toward average.</p>
      <label class="field">Show at least<select class="min">${[1, 2, 4].map((k) => `<option value="${(k * d.min_balls) / 6}">${(k * d.min_balls) / 6} overs</option>`).join("")}</select></label>
      <div class="tablebox"></div>`),
    step("One bowler, over by over", `<p>Tap a name above. Each bar is one of their last (up to 60) death overs; the line is the league's average over.</p><h3 class="who"></h3><div class="m" aria-live="polite"></div>`));
  const box = $(body, ".tablebox");
  const show = (b: any) => {
    $(body, ".who").textContent = `${b.name}: ${signed(b.mean, 2)} runs an over against expected`;
    $(body, ".m").innerHTML = manhattan(b.series, { ref: d.league_econ, label: "runs conceded, one bar per over, oldest first", highlight: (i) => b.series[i] > 15 });
  };
  const draw = (min: number) => {
    box.innerHTML = `<table class="plain"><thead><tr><th>Bowler</th><th>Overs</th><th>Economy</th><th>Against expected</th><th>Decision</th></tr></thead><tbody>${d.bowlers.filter((b: any) => b.overs >= min).slice(0, 15).map((b: any) =>
      `<tr><td><button type="button" class="link" data-id="${b.id}">${esc(b.name)}</button></td><td>${b.overs}</td><td>${num(b.econ, 2)}</td><td>${signed(b.mean, 2)} (${signed(b.shrunk, 2)})</td><td>${tag(b.verdict)}</td></tr>`).join("")}</tbody></table>`;
    box.querySelectorAll<HTMLButtonElement>("button").forEach((btn) => btn.addEventListener("click", () => show(d.bowlers.find((b: any) => b.id === btn.dataset.id))));
  };
  const min = $<HTMLSelectElement>(body, ".min");
  min.addEventListener("change", () => draw(Number(min.value)));
  draw(d.min_balls / 6);
  show(d.bowlers[0]);
  return `Most bowlers cannot be told apart from average. The expected figure does not know who was batting or how the chase stood, and captains choose who bowls these overs.`;
}

function chase(body: HTMLElement, d: any): string {
  const labels: string[] = IPL || FMT === "t20i" ? ["on top", "0–2 behind", "2–4 behind", "4+ behind"] : d.gap_bands;
  const outliers = d.batters.filter((b: any) => b.verdict === "some" || b.verdict === "strong");
  add(body,
    step("Pressure, measured", `<p>For every ball in a chase I take the <em>required run rate</em> (what you need per over) minus the <em>current run rate</em> (what you have managed), read at the start of the over. ${FMT === "odi" ? "In one-day cricket I divide one by the other instead, start after ten overs and stop once fewer than 15 runs are needed. A ratio of 1 or less means the chase is on track." : "Zero or less means the chase is on track."}
      Then each batter's scoring when behind is set against their scoring when on top, and that swing is compared with everyone else's in the same kind of spot.</p>`),
    step("Pick a batter", `<div class="pick"></div><div class="c" aria-live="polite"></div><p class="fine">The shaded area is a 95% range. Few balls, wide area. These are raw, unadjusted strike rates: a jump far behind the rate is partly just the death overs.</p>`),
    step("The outliers", `<p>After allowing for ${d.tests} batters being checked, these differ.</p><table class="plain"><tbody>${outliers.map((b: any) =>
      `<tr><td>${esc(b.name)}</td><td>${b.y > 0 ? "speeds up more than most" : "speeds up less than most"}</td><td>${change(b.y)} (shrunk ${change(b.shrunk)})</td><td>${tag(b.verdict)}</td></tr>`).join("")}</tbody></table>`));
  const batters = [...d.batters].sort((a: any, b: any) => b.balls - a.balls);
  const c = $(body, ".c");
  const show = (b: any) => {
    const curve = (rows: number[][]) => rows.map(([n, r, r2]) => meanInterval(n, r, r2).map((x) => 100 * x));
    const me = curve(b.bands), lg = curve(d.league);
    c.innerHTML = lines(labels, [
      { name: "Everyone", cls: "a", y: lg.map((x) => x[0]) },
      { name: b.name, cls: "b", y: me.map((x, i) => (b.bands[i][0] >= 10 ? x[0] : null)), lo: me.map((x) => x[1]), hi: me.map((x) => Math.min(x[2], 300)) },
    ], "strike rate by how far behind the chase is") + `<p>${b.y > 0 && (b.verdict === "some" || b.verdict === "strong") ? "Clearly speeds up more than most, the opposite of freezing." : tag(b.verdict)} Balls in each group: ${b.bands.map((x: number[]) => x[0]).join(", ")}.</p>`;
  };
  const start = batters.find((b: any) => b.name === "MS Dhoni") ?? batters[0];
  $(body, ".pick").append(picker("Batter", batters as any[], start, show));
  show(start);
  return !outliers.length ? `No batter responds to a slipping chase clearly differently from the rest.`
    : outliers.every((b: any) => b.y > 0) ? `Some chasers do respond differently, but in these data the ones who stand out respond by scoring faster.`
    : `A few batters respond differently from the rest; the table says which way.`;
}

function impact(body: HTMLElement, d: any): string {
  add(body,
    step("The rule", `<p>From ${d.rule_year}, each side could swap in one extra player during a match. Scores have been huge since. But they were rising before, so "higher than before" is not enough.
      The question is whether they are higher than the old trend pointed to.</p>`),
    step("Choose your yardstick", `<div class="pick"></div><div class="c" aria-live="polite"></div>`),
    step("What this cannot tell you", `<p>The rule arrived alongside everything else: bolder batting, different pitches, better bats, new review rules. There is no parallel IPL without the rule to compare against.
      The straight and curved trends allow for seasons played partly or wholly outside India; the five-season average does not. Four seasons after a change is still a small number.</p>`));
  let col = "first", base = "linear";
  const c = $(body, ".c");
  const draw = () => {
    const x = d.baselines[col][base];
    const years = d.seasons.map((s: any) => s.season);
    const fitted = years.map((y: number, i: number) => {
      if (base !== "flat") return y >= d.rule_year ? x.pred[y - d.rule_year] : x.fitted[i];
      return y >= d.rule_year - 5 ? x.pred[0] : null;
    });
    c.innerHTML = lines(years, [{ name: "Old trend", cls: "a", y: fitted }, { name: "What happened", cls: "b", y: d.seasons.map((s: any) => s[col]) }], `season average: ${d.baselines[col].label}`) +
      `<p>From ${d.rule_year} it ran ${signed(x.excess)} against this yardstick (plausibly ${signed(x.lo)} to ${signed(x.hi)}). ${tag(x.verdict)}</p>`;
  };
  $(body, ".pick").append(
    select("Measure", [["first", "first-innings score"], ["second", "second-innings score"], ["sixes_per_match", "sixes per match"]], col, (v) => { col = v; draw(); }),
    select("Old trend drawn as", [["linear", "a straight line"], ["quadratic", "a curve"], ["flat", "the last five seasons' average"]], base, (v) => { base = v; draw(); }),
  );
  draw();
  return `With a straight-line or flat yardstick the jump is clear. Let the old trend curve and the estimate is still about ${num(d.baselines.first.quadratic.excess, 0)} runs, but the range widens to include zero. Scoring rose; "because of the rule" is not something I can prove.`;
}

const GROUND: Record<string, string> = {
  "Sawai Mansingh Stadium": "Jaipur", "Sheikh Zayed Stadium": "Abu Dhabi", "Eden Gardens": "Kolkata",
  "Dr DY Patil Sports Academy": "DY Patil", "Wankhede Stadium": "Wankhede", "M Chinnaswamy Stadium": "Bengaluru",
  "Punjab Cricket Association IS Bindra Stadium": "Mohali", "Rajiv Gandhi International Stadium": "Hyderabad",
  "Arun Jaitley Stadium": "Delhi", "Narendra Modi Stadium": "Ahmedabad", "Maharashtra Cricket Association Stadium": "Pune",
  "MA Chidambaram Stadium": "Chennai", "Dubai International Cricket Stadium": "Dubai",
};

function toss(body: HTMLElement, d: any): string {
  add(body,
    step("What each ground is compared with", `<p>Across ${commas(d.matches)} decided matches the side batting second won ${pct(d.league_chase_rate)}. ${Math.abs(d.league_chase_rate - 0.5) < 0.02 ? "That is close to even, but it moves by season." : "That is not 50%, and it moves by season."}
      So each ground is measured against what the other grounds did in the same seasons.</p>`),
    step("Ground by ground", `<p>Chase wins above or below expected, for grounds with ${d.min_matches}+ matches.</p>
      <label class="field">Matches counted<select class="mode"><option value="all">all of them</option><option value="forced">only where the chasing side lost the toss</option></select></label>
      <div class="c" aria-live="polite"></div>
      <p class="fine">Why the second view? Captains choose to chase where they think chasing works, and home sides know their ground.${IPL ? "" : " Home advantage and the gap in strength between the two sides are not separated out here."} A side that lost the toss did not choose, though the other captain did.</p>`),
    step("Correcting for several grounds", `<p>Check ${d.tests} grounds and one or two will look odd by luck. A <em>Benjamini–Hochberg correction</em> raises the bar to match how many looks you took. Grounds that clear it: ${d.passed_bh}.</p>`));
  const c = $(body, ".c");
  const draw = (mode: string) => {
    const forced = mode === "forced";
    const rows = d.venues.filter((v: any) => !forced || v.forced_excess !== null).map((v: any) => {
      return { label: `${GROUND[v.venue] ?? v.venue.replace(/( International)?( Cricket)? (Stadium|Ground)$/, "")} (${forced ? v.forced_n : v.matches})`, est: forced ? v.forced_excess : v.excess, lo: forced ? v.forced_lo : v.lo, hi: forced ? v.forced_hi : v.hi };
    });
    const end = Math.ceil(10 * Math.max(...rows.flatMap((r: any) => [Math.abs(r.lo), Math.abs(r.hi)]))) / 10;
    c.innerHTML = intervals(rows, { min: -end, max: end, zero: 0, fmt: (x) => `${signed(100 * x, 0)} pts`, axis: "vs expected, corrected range" });
  };
  const mode = $<HTMLSelectElement>(body, ".mode");
  mode.addEventListener("change", () => draw(mode.value));
  draw("all");
  return d.passed_bh ? `${d.passed_bh} of ${d.tests} grounds ${d.passed_bh === 1 ? "leans" : "lean"} one way by more than luck would explain.` : `Some grounds lean one way, but not by more than luck could manage across this many matches.`;
}
