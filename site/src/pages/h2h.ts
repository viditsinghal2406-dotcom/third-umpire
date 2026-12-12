import { load, sum, type Meta, type PlayerFile } from "../data";
import { wilson } from "../stats";
import { count, say } from "../plain";
import { commas, el, esc, intervals, num, pct, picker, select, tag } from "../ui";

interface Pairs { ids: string[]; names: string[]; kappa: number; league_rate: number; rows: number[][] }
const state = { mode: "bowler", bat: "V Kohli", bowl: "", k: -1 };

export async function h2h(meta: Meta): Promise<HTMLElement> {
  const [pairs, h1] = await Promise.all([load<Pairs>("pairs.json"), load<any>("h1_matchups.json")]);
  const root = el(`<div><h1>Head to head</h1>
    <p class="lede">"He owns him." Maybe. A batter and a bowler might meet for thirty balls in a whole career, so
    the raw record lurches about. I also show a <em>shrunk</em> estimate: the raw figure pulled toward what you
    would expect from the two players' records against everybody. The fewer the balls, the harder the pull.</p>
    <form class="controls" onsubmit="return false"></form><div class="out" aria-live="polite"></div></div>`);
  const form = root.querySelector("form")!, out = root.querySelector<HTMLElement>(".out")!;

  const batters = [...new Set(pairs.rows.map((r) => r[0]))].map((i) => ({ i, name: pairs.names[i], n: 0 }));
  const faced = new Map<number, number>();
  for (const r of pairs.rows) faced.set(r[0], (faced.get(r[0]) ?? 0) + r[2]);
  batters.forEach((b) => (b.n = faced.get(b.i)!));
  batters.sort((a, b) => b.n - a.n);

  async function render() {
    const me = batters.find((b) => b.name === state.bat) ?? batters[0];
    const mine = pairs.rows.filter((r) => r[0] === me.i).sort((a, b) => b[2] - a[2]).map((r) => ({ name: pairs.names[r[1]], r }));
    const them = mine.find((m) => m.name === state.bowl) ?? mine[0];
    form.replaceChildren(
      picker("Batter", batters, me, (b) => { state.bat = b.name; state.bowl = ""; state.k = -1; render(); }),
      select("Against", [["bowler", "one bowler"], ["style", "each type of bowling"]], state.mode, (v) => { state.mode = v; render(); }),
      ...(state.mode === "bowler" ? [picker("Bowler", mine, them, (m) => { state.bowl = m.name; state.k = -1; render(); })] : []),
    );
    if (state.mode === "style") return styles(me.i);

    const [, , balls, runs, outs, dots, bnd, exp] = them.r;
    out.innerHTML = `<p class="count">${count(balls, "ball", "balls")}. ${count(runs, "run", "runs")}, out ${outs} ${outs === 1 ? "time" : "times"}. Strike rate ${num((100 * runs) / balls, 0)}.</p>
      <label class="field wide">How much should I trust the two players' general records? <span class="k"></span>
        <input type="range" min="1" max="7" step="0.05"></label>
      <div class="chartbox"></div>
      <p class="fine">Fitted strength across all pairs: about ${commas(Math.round(pairs.kappa))} balls' worth. That is ${pairs.kappa > 1e5 ? "enormous" : "far more than any two players meet"}. It says that
      once you know how often this batter gets out and how often this bowler takes wickets, the history between the two
      of them adds ${pairs.kappa > 1e5 ? "nothing I can detect" : "very little"}. Drag the slider left to see what believing the raw record would look like.</p>
      <p>Boundary balls ${pct(bnd / balls)} (plausibly ${pct(wilson(bnd, balls)[0])} to ${pct(wilson(bnd, balls)[1])}).
      Dot balls ${pct(dots / balls)} (${pct(wilson(dots, balls)[0])} to ${pct(wilson(dots, balls)[1])}).</p>`;
    say(root, `<p>${esc(me.name)} and ${esc(them.name)} have met for ${count(balls, "ball", "balls")}: ${count(outs, "time", "times")} out. From how each does against everybody, you would expect about ${num(balls * exp, 1)}.</p>`);
    const slider = out.querySelector("input")!, box = out.querySelector<HTMLElement>(".chartbox")!;
    slider.value = String(state.k > 0 ? state.k : Math.min(7, Math.log10(pairs.kappa)));
    const draw = () => {
      const k = 10 ** Number(slider.value);
      const shrunk = (outs + k * exp) / (balls + k);
      const [lo, hi] = wilson(outs, balls);
      out.querySelector(".k")!.textContent = `(worth ${commas(Math.round(k))} balls)`;
      box.innerHTML = intervals([{ label: "Out, per 100 balls", est: 100 * shrunk, lo: 100 * lo, hi: 100 * hi, mark: 100 * exp, alt: (100 * outs) / balls }],
        { min: 0, fmt: (x) => num(x, 1), axis: "dismissals per 100 balls" }) +
        `<p class="legend"><span class="k-dot">shrunk estimate</span> <span class="k-alt">raw record</span> <span class="k-mark">expected from the two players</span> <span class="k-line">95% range of the raw record</span></p>`;
    };
    slider.addEventListener("input", () => { state.k = Number(slider.value); draw(); });
    draw();
  }

  async function styles(i: number) {
    const id = pairs.ids[i], name = pairs.names[i];
    say(root, `<p>How often ${esc(name)} gets out to each kind of bowling, compared with what is normal for the balls faced. Right of the middle line means out more often than normal.</p>`);
    const rec = h1.batters[id];
    if (!rec) {
      const p = meta.players.find((x) => x.id === id);
      if (!p?.bat) { out.innerHTML = `<p class="empty">Not enough balls from ${esc(name)} to compare bowling types.</p>`; return; }
      const f = await load<PlayerFile>(`batters/${id}.json`);
      out.innerHTML = `<p class="empty">${esc(name)} ${h1.min_expected ? "does not have a long enough record" : `has not been out ${h1.min_d} times in ${h1.min_balls}+ balls`}, so I don't compare types. Balls faced: ${commas(sum(f.r, 5).balls)}.</p>`;
      return;
    }
    const rows = Object.entries<any>(rec.styles);
    out.innerHTML = `<p>How often ${esc(name)} gets out to each type, against what the overs and their time at the crease would predict.
      1.00× is exactly as expected. Right of the line means out <em>more</em> often.</p>
      ${intervals(rows.map(([s, r]) => ({ label: `${s} (${r.balls})`, est: r.shrunk, lo: r.lo90, hi: r.hi90, alt: r.or })),
        { min: -1.6, max: 1.6, zero: 0, fmt: (x) => `${Math.exp(x).toFixed(2)}×`, axis: "out more often than expected →" })}
      <p class="legend"><span class="k-dot">shrunk estimate</span> <span class="k-alt">raw record</span> <span class="k-line">90% range of the raw record</span>. Numbers in brackets are balls faced.</p>
      <table class="plain"><tbody>${rows.map(([s, r]) => `<tr><td>${s}</td><td>out ${r.d}, expected ${num(r.exp, 1)}</td><td>${tag(r.v)}</td></tr>`).join("")}</tbody></table>
      <p class="fine">The decisions allow for ${commas(h1.tests)} batter-and-type combinations being checked at once, which makes the bar much higher than the ranges above suggest. ${pct(rec.unknown_share)} of their balls came from bowlers with no recorded style and are left out.</p>`;
  }

  await render();
  return root;
}
