import { load, type Meta } from "../data";
import { benjaminiHochberg, mulberry32, wilson } from "../stats";
import { el, esc, intervals, num, pct, responsive, size } from "../ui";

export async function fooled(_: unknown): Promise<HTMLElement> {
  // the demonstrations always use the IPL, which has every ingredient they need
  const meta = await load<any>("meta.json", "ipl");
  return demos(meta);
}

async function demos(meta: Meta & { run_dist?: number[][] }): Promise<HTMLElement> {
  const [h2, h5, h8] = await Promise.all(["h2_nineties", "h5_death_overs", "h8_toss_venue"].map((f) => load<any>(`${f}.json`, "ipl")));
  const root = el(`<div class="case"><h1>How to not fool yourself</h1>
    <p class="lede">Four ways cricket numbers trick smart people, me included. Each has something to poke.</p>
    <section class="step"><h2>Small samples</h2>
      <p>A <em>strike rate</em> is runs per 100 balls. Below are 25 copies of one imaginary batter who never changes: every ball is drawn from the real IPL mix of dots, singles, fours and sixes. Only the number of balls differs.</p>
      <label class="field wide">Balls each: <output></output><input type="range" min="10" max="600" step="10" value="30" class="balls"></label>
      <button type="button" class="again1">Bat again</button><div class="c1" aria-live="polite"></div></section>
    <section class="step"><h2>Multiple comparisons</h2>
      <p>Take the ${h8.venues.length} grounds in case 8, keep their real match counts, and replace every result with a coin weighted to ${pct(h8.league_chase_rate)}. No ground is special. A <em>p-value</em> says how often pure luck would look at least this odd. Below 0.05 is the usual "that's interesting" line. I start you on a replay where luck fooled it.</p>
      <button type="button" class="again2">Replay every ground's history</button><div class="c2" aria-live="polite"></div></section>
    <section class="step"><h2>Selection effects</h2>
      <p>${h2.reached["90"]} innings reached ninety. Ask how often those innings got out in the seventies and the answer is never. They could not have, or they would not be on your list.</p>
      <label class="field">How to count<select class="sel"><option value="naive">Only innings that reached 90</option><option value="fair">Everyone who reached each score</option></select></label><div class="c3" aria-live="polite"></div></section>
    <section class="step"><h2>Regression to the mean</h2>
      <p>Take each death bowler's recent overs and cut them into an earlier half and a later half. Pick the ten best in the earlier half. Their figures were part skill and part luck, and luck does not carry over. Hollow dot: earlier half. Filled: later half. The dashed line is the league.</p>
      <div class="c4"></div></section></div>`);

  const dist = meta.run_dist!;
  const slider = root.querySelector<HTMLInputElement>(".balls")!;
  let s1 = 1;
  const draw1 = () => {
    const balls = Number(slider.value);
    const r = mulberry32(s1);
    const rates = Array.from({ length: 25 }, () => {
      let runs = 0;
      for (let b = 0; b < balls; b++) {
        let u = r(), k = 0;
        while (k < dist.length - 1 && u > dist[k][1]) u -= dist[k++][1];
        runs += dist[k][0];
      }
      return (100 * runs) / balls;
    }).sort((a, b) => a - b);
    const truth = 100 * dist.reduce((s, [v, p]) => s + v * p, 0);
    slider.parentElement!.querySelector("output")!.textContent = String(balls);
    const strip = responsive((W, slim) => {
      const x = (v: number) => 20 + (Math.min(250, v) / 250) * (W - 40);
      return `<svg class="${size(slim)}" viewBox="0 0 ${W} 90" role="img" aria-label="25 strike rates from ${num(rates[0], 0)} to ${num(rates[24], 0)}">
      <line class="zero" x1="${x(truth)}" x2="${x(truth)}" y1="8" y2="62"/>${rates.map((v, i) => `<circle class="dot" cx="${x(v)}" cy="${20 + (i % 5) * 9}" r="4"/>`).join("")}
      ${[0, 50, 100, 150, 200, 250].map((t) => `<text class="tick" x="${x(t)}" y="80" text-anchor="middle">${t}</text>`).join("")}</svg>`;
    });
    root.querySelector(".c1")!.innerHTML = `<figure class="chart">${strip}</figure>
      <p>True strike rate ${num(truth, 0)}. After ${balls} balls these identical batters look anywhere from ${num(rates[0], 0)} to ${num(rates[24], 0)}.</p>`;
  };
  slider.addEventListener("input", draw1);
  root.querySelector(".again1")!.addEventListener("click", () => { s1++; draw1(); });
  draw1();

  let s2 = 11;
  const draw2 = (): boolean => {
    const r = mulberry32(s2++), p0 = h8.league_chase_rate;
    const res: { venue: string; matches: number; wins: number; p: number }[] = h8.venues.map((v: any) => {
      let wins = 0;
      for (let i = 0; i < v.matches; i++) wins += r() < p0 ? 1 : 0;
      const z = Math.abs(wins - v.matches * p0) / Math.sqrt(v.matches * p0 * (1 - p0));
      return { venue: v.venue, matches: v.matches, wins, p: erfc(z / Math.SQRT2) };
    });
    const survivors = benjaminiHochberg(res.map((x) => x.p), 0.1).filter(Boolean).length;
    const raw = res.filter((x) => x.p < 0.05).length;
    root.querySelector(".c2")!.innerHTML = `<p class="fine">The four oddest this time:</p><table class="plain"><tbody>${[...res].sort((a, b) => a.p - b.p).slice(0, 4).map((x) =>
      `<tr><td>${esc(x.venue)}</td><td>${x.wins} of ${x.matches} chases won</td><td>p = ${num(x.p, 3)}</td></tr>`).join("")}</tbody></table>
      <p>Pure luck, this time: <b>${raw}</b> ${raw === 1 ? "ground looks" : "grounds look"} special at p below 0.05. After correcting for ${res.length} looks: <b>${survivors}</b>. Press it a few times.</p>`;
    return raw > 0 && survivors === 0;
  };
  root.querySelector(".again2")!.addEventListener("click", () => draw2());
  for (let tries = 0; tries < 200 && !draw2(); tries++);

  const sel = root.querySelector<HTMLSelectElement>(".sel")!;
  const draw3 = () => {
    const rows = [70, 80, 90].map((b) => {
      const x = h2.bands[b];
      const [lo, hi] = wilson(x.outs, x.balls);
      return sel.value === "naive" && b < 90 ? { label: `in the ${b}s`, est: 0, lo: 0, hi: 0 } : { label: `in the ${b}s`, est: (100 * x.outs) / x.balls, lo: 100 * lo, hi: 100 * hi };
    });
    root.querySelector(".c3")!.innerHTML = intervals(rows, { min: 0, max: 14, fmt: (v) => num(v, 1), axis: "dismissals per 100 balls" }) +
      `<p>${sel.value === "naive" ? "The nineties look deadly next to two bands where nobody could get out." : "Judged fairly, the nineties have a lot more company."}</p>`;
  };
  sel.addEventListener("change", draw3);
  draw3();

  const avg = (a: number[]) => a.reduce((s, v) => s + v, 0) / a.length;
  const halves = h5.bowlers.filter((b: any) => b.series.length >= 30).map((b: any) => {
    const k = Math.floor(b.series.length / 2);
    return { name: b.name as string, a: avg(b.series.slice(0, k)), b: avg(b.series.slice(k)) };
  }).sort((x: any, y: any) => x.a - y.a).slice(0, 10) as { name: string; a: number; b: number }[];
  root.querySelector(".c4")!.innerHTML = intervals(halves.map((h) => ({ label: h.name, est: h.b, alt: h.a, lo: Math.min(h.a, h.b), hi: Math.max(h.a, h.b) })),
    { min: 5, max: 13, zero: h5.league_econ, fmt: (v) => num(v, 1), axis: "runs per death over" }) +
    `<p>These ten averaged ${num(avg(halves.map((h) => h.a)), 2)} an over early and ${num(avg(halves.map((h) => h.b)), 2)} later, against a league ${num(h5.league_econ, 2)}. Some of that drift is also scoring rising over the years, which is one more thing to allow for.</p>`;
  return root;
}

/** Complementary error function (Numerical Recipes approximation), enough for a demo p-value. */
function erfc(x: number): number {
  const t = 1 / (1 + 0.5 * Math.abs(x));
  const c = [-1.26551223, 1.00002368, 0.37409196, 0.09678418, -0.18628806, 0.27886807, -1.13520398, 1.48851587, -0.82215223, 0.17087277];
  const r = t * Math.exp(-x * x + c.reduceRight((acc, k) => acc * t + k, 0));
  return x >= 0 ? r : 2 - r;
}
