import { load, minus, sum, type Meta, type Player, type PlayerFile, type Row, type Totals } from "../data";
import { meanInterval, verdict, wilson, type Label } from "../stats";
import { count, say } from "../plain";
import { commas, el, esc, intervals, num, pct, picker, select, tag } from "../ui";

interface League { bat: Row[]; bowl: Row[]; bat_v: Row[]; bowl_v: Row[] }
const MIN = 60;
// nothing is being "claimed" here, so the decisions are worded as comparisons
const WORDS: Record<Label, string> = { strong: "Clearly different", some: "Somewhat different", myth: "About the same", cant_tell: "Can't tell yet", not_enough: "Not enough balls to say" };
const state = { role: "bat", id: "", phase: -1, style: -1, wkt: -1, ctx: -1, from: 0, to: 3, venue: -1 };

interface Metric { name: string; help: string; est: number; lo: number; hi: number; base: number; fmt: (x: number) => string }

function metrics(p: Totals, b: Totals, bat: boolean, deff: number[]): Metric[] {
  // stretch each side of a range to allow for balls coming in innings-sized bunches
  const widen = (m: Metric, d: number): Metric => ({ ...m, lo: Math.max(0, m.est - (m.est - m.lo) * Math.sqrt(d)), hi: m.est + (m.hi - m.est) * Math.sqrt(d) });
  const perBall = meanInterval(p.balls, p.runs, p.runs2);
  const k = bat ? 100 : 6;
  const share = (name: string, help: string, x: number, bx: number, scale = 1, fmt = (v: number) => pct(v)): Metric => {
    const [lo, hi] = wilson(x, p.balls);
    return { name, help, est: (x / p.balls) * scale, lo: lo * scale, hi: hi * scale, base: (bx / b.balls) * scale, fmt };
  };
  const raw: Metric[] = [
    { name: bat ? "Strike rate" : "Economy", help: bat ? "Runs per 100 balls faced." : "Runs conceded per six legal balls (byes and leg-byes not counted).",
      est: perBall[0] * k, lo: perBall[1] * k, hi: perBall[2] * k, base: (b.runs / b.balls) * k, fmt: (v) => num(v, bat ? 0 : 2) },
    share(bat ? "Dismissals per 100 balls" : "Wickets per 100 balls", "Only wickets the bowler gets credit for, so no run-outs.", p.outs, b.outs, 100, (v) => num(v, 1)),
    share("Boundary balls", bat ? "Share of balls hit for four or six." : "Share of balls hit for four or six.", p.bnd, b.bnd),
    share("Dot balls", bat ? "Share of balls with nothing off the bat." : "Share of legal balls with no run at all.", p.dots, b.dots),
  ];
  return raw.map((m, i) => widen(m, deff[i]));
}

function call(m: Metric, balls: number): Label {
  if (!m.base) return "not_enough";
  const rel = (v: number) => v / m.base - 1;
  return verdict(rel(m.est), rel(m.lo), rel(m.hi), balls, MIN, 0.1, m.base < m.lo || m.base > m.hi);
}

export async function explorer(meta: Meta): Promise<HTMLElement> {
  const league = await load<League>("league.json");
  const root = el(`<div><h1>Player by situation</h1>
    <p class="lede">Pick someone, then narrow the situation. I compare them with everyone else in the slice you
    picked. The line with the whiskers is the range the true figure plausibly sits in (a 95% interval:
    wide means few balls, and it is stretched a little because balls arrive in innings-sized bunches). The red tick is the rest of the league.</p>
    <form class="controls" onsubmit="return false"></form><div class="out" aria-live="polite"></div>
    <p class="fine">The more slices you try, the more likely one looks dramatic by luck. These checks look at one
    slice at a time and do not correct for how many you have clicked. <a href="#/fooled">Why that matters.</a></p></div>`);
  const form = root.querySelector("form")!, out = root.querySelector<HTMLElement>(".out")!;
  const d = meta.dims;
  const opts = (xs: string[], any: string): [string, string][] => [["-1", any], ...xs.map((x, i) => [String(i), x] as [string, string])];

  function pool() { return meta.players.filter((p) => (state.role === "bat" ? p.bat : p.bowl)).sort((a, b) => (b[state.role as "bat"] ?? 0) - (a[state.role as "bat"] ?? 0)); }

  function controls() {
    const bat = state.role === "bat";
    const list = pool();
    let me = list.find((p) => p.id === state.id);
    if (!me) { me = list.find((p) => p.name === (bat ? "V Kohli" : "JJ Bumrah")) ?? list[0]; state.id = me.id; }
    const set = (k: keyof typeof state) => (v: string) => { (state as any)[k] = Number(v); controls(); render(); };
    const venueOn = state.venue >= 0;
    form.replaceChildren(
      select("Look at a", [["bat", "batter"], ["bowl", "bowler"]], state.role, (v) => { state.role = v; state.style = -1; state.id = ""; controls(); render(); }),
      picker<Player>("Player", list, me, (p) => { state.id = p.id; render(); }),
      select("Phase", opts(meta.format === "ipl" || meta.format === "t20i" ? ["overs 1–6", "overs 7–15", "overs 16–20"] : d.phase, "any over"), String(state.phase), set("phase")),
      select(bat ? "Facing" : "Bowling to", opts(bat ? d.style.slice(0, -1) : ["right-handers", "left-handers"], bat ? "any bowling" : "any batter"), String(state.style), set("style")),
      select("Wickets down", opts(d.wickets, "any"), String(state.wkt), set("wkt")),
      select("Match situation", opts(meta.format === "ipl" || meta.format === "t20i" ? ["batting first", "chasing, under 8 an over needed", "chasing, 8 to 10 needed", "chasing, 10 to 12 needed", "chasing, 12 or more needed"] : d.context, "any"), String(state.ctx), set("ctx")),
      select("From season", d.seasons.map((s, i) => [String(i), s]), String(state.from), set("from")),
      select("To season", d.seasons.map((s, i) => [String(i), s]), String(state.to), set("to")),
      select("Or one ground", opts(d.venues, "all grounds"), String(state.venue), set("venue")),
    );
    if (venueOn) form.querySelectorAll("select").forEach((s, i) => { if (i >= 1 && i <= 4) s.disabled = true; });
  }

  async function render() {
    const role = state.role, id = state.id, bat = role === "bat";
    const file = await load<PlayerFile>(`${bat ? "batters" : "bowlers"}/${id}.json`);
    if (role !== state.role || id !== state.id) return;
    const lo = Math.min(state.from, state.to), hi = Math.max(state.from, state.to);
    const inGrid = (r: Row) => [state.phase, state.style, state.wkt, state.ctx].every((v, i) => v < 0 || r[i] === v) && r[4] >= lo && r[4] <= hi;
    const atVenue = (r: Row) => r[0] === state.venue && r[1] >= lo && r[1] <= hi;
    const venue = state.venue >= 0;
    const p = venue ? sum(file.v.filter(atVenue), 2) : sum(file.r.filter(inGrid), 5);
    const all = venue ? sum((bat ? league.bat_v : league.bowl_v).filter(atVenue), 2) : sum((bat ? league.bat : league.bowl).filter(inGrid), 5);
    const rest = minus(all, p);
    const name = meta.players.find((x) => x.id === id)!.name;
    if (!p.balls || !rest.balls) { out.innerHTML = `<p class="empty">${esc(name)} has no balls in that situation. Loosen a filter.</p>`; say(root, `<p>${esc(name)} never met that situation. Loosen one of the choices.</p>`); return; }
    const ms = metrics(p, rest, bat, meta.deff[bat ? "bat" : "bowl"]);
    const head = call(ms[0], p.balls);
    const m = ms[0];
    const direction = m.est > m.base ? (bat ? "quicker" : "more expensive") : (bat ? "slower" : "cheaper");
    const sentence = head === "not_enough" ? `${count(p.balls, "ball is", "balls is")} too few. I need at least ${MIN} before I will say anything.`
      : head === "strong" || head === "some" ? `${esc(name)} is ${direction} here than the rest of the league: ${m.fmt(m.est)} against ${m.fmt(m.base)}.`
      : head === "myth" ? `Near enough the same as everyone else here: ${m.fmt(m.est)} against ${m.fmt(m.base)}.`
      : `${m.fmt(m.est)} against the league's ${m.fmt(m.base)}, but the plausible range (${m.fmt(m.lo)} to ${m.fmt(m.hi)}) is too wide to call it.`;
    say(root, `<p>${sentence}</p>`);
    out.innerHTML = `<div class="headline">${tag(head, WORDS)}<p>${sentence}</p><p class="count">${count(p.balls, "ball", "balls")}, compared with ${commas(rest.balls)} by everyone else.</p></div>
      <div class="metrics">${ms.map((x) => `<section><h3>${x.name} ${tag(call(x, p.balls), WORDS)}</h3><p class="fine">${x.help}</p>
        ${intervals([{ label: name, est: x.est, lo: x.lo, hi: x.hi, mark: x.base }], { min: 0, max: Math.max(x.hi, x.base) * 1.15, fmt: x.fmt, axis: `league ${x.fmt(x.base)}` })}</section>`).join("")}</div>`;
  }

  controls();
  await render();
  return root;
}
