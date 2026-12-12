import { LABEL_TEXT, type Label } from "./stats";

export const esc = (s: unknown) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]!));
export const pct = (x: number, d = 1) => `${(100 * x).toFixed(d)}%`;
export const num = (x: number, d = 1) => x.toFixed(d);
export const commas = (x: number) => x.toLocaleString("en-US");
export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Phones get a narrower drawing so the text stays readable instead of shrinking with the chart. */
const narrow = () => matchMedia("(max-width: 560px)").matches;

export function el(html: string): HTMLElement {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild as HTMLElement;
}

export const tag = (v: Label, words: Record<Label, string> = LABEL_TEXT) => `<span class="tag ${v}">${words[v]}</span>`;

/** Ball tracking follows the decision: hitting, clipping the bails, going over, or lost. */
const TRACK: Record<Label, { path: string; end: [number, number]; ruling: string }> = {
  strong: { path: "M14 30 Q 110 6 176 78 Q 240 46 290 58", end: [290, 58], ruling: "hitting" },
  some: { path: "M14 30 Q 110 6 176 78 Q 230 30 287 41", end: [287, 41], ruling: "umpire's call" },
  cant_tell: { path: "M14 30 Q 110 6 176 78 Q 230 30 287 41", end: [287, 41], ruling: "umpire's call" },
  myth: { path: "M14 30 Q 110 6 176 78 Q 232 4 306 20", end: [306, 20], ruling: "missing" },
  not_enough: { path: "M14 30 Q 70 14 112 46", end: [112, 46], ruling: "no tracking" },
};

/** The review screen: waits until scrolled into view, draws the ball's path, then shows the call. */
export function decision(v: Label, claim: string, why: string): HTMLElement {
  const node = el(`<section class="review" aria-label="Verdict">
    <div class="screen">
      <svg viewBox="0 0 320 90" aria-hidden="true">
        <path class="pitch" d="M10 80 H310"/><path class="stumps" d="M286 80 V42 M293 80 V42 M300 80 V42"/>
        <path class="track" pathLength="1" d="${TRACK[v].path}"/>
        <circle class="ball" cx="${TRACK[v].end[0]}" cy="${TRACK[v].end[1]}" r="5"/>
        <text class="ruling" x="160" y="14">${TRACK[v].ruling}</text>
      </svg>
      <p class="claim">${claim}</p>
      <p class="call ${v}">${LABEL_TEXT[v]}</p>
    </div>
    <p class="why">${why}</p>
  </section>`);
  if (reducedMotion() || !("IntersectionObserver" in window)) node.classList.add("shown");
  else {
    const io = new IntersectionObserver((es) => {
      if (es.some((e) => e.isIntersecting)) { node.classList.add("shown"); io.disconnect(); }
    }, { threshold: 0.4 });
    io.observe(node);
  }
  return node;
}

export interface IntervalRow { label: string; est: number; lo: number; hi: number; mark?: number; alt?: number; note?: string }

/** Horizontal dot-and-whisker chart drawn as SVG. `mark` is a comparison tick, `alt` a hollow second dot. */
export function intervals(rows: IntervalRow[], o: { min?: number; max?: number; zero?: number; fmt: (x: number) => string; axis: string }): string {
  const vals = rows.flatMap((r) => [r.lo, r.hi, r.mark ?? r.est, r.alt ?? r.est]);
  const min = o.min ?? Math.min(...vals, o.zero ?? Infinity), max = o.max ?? Math.max(...vals, o.zero ?? -Infinity);
  const span = max - min || 1;
  const slim = narrow();
  const W = slim ? 360 : 640, L = slim ? 132 : 190, R = slim ? 66 : 60, H = 34;
  const short = (s: string) => (slim && s.length > 16 ? `${s.slice(0, 15)}…` : s);
  const x = (v: number) => L + ((Math.min(max, Math.max(min, v)) - min) / span) * (W - L - R);
  const h = rows.length * H + 48;
  const body = rows.map((r, i) => {
    const y = i * H + 20;
    return `<g><text x="${L - 10}" y="${y + 4}" text-anchor="end">${esc(short(r.label))}</text>
      <line class="rule" x1="${L}" x2="${W - R}" y1="${y + H / 2}" y2="${y + H / 2}"/>
      <line class="whisker" x1="${x(r.lo)}" x2="${x(r.hi)}" y1="${y}" y2="${y}"/>
      ${r.mark === undefined ? "" : `<line class="mark" x1="${x(r.mark)}" x2="${x(r.mark)}" y1="${y - 9}" y2="${y + 9}"/>`}
      <circle class="dot" cx="${x(r.est)}" cy="${y}" r="5"/>
      ${r.alt === undefined ? "" : `<circle class="alt" cx="${x(r.alt)}" cy="${y}" r="5"/>`}
      <text class="val" x="${W - R + 8}" y="${y + 4}">${o.fmt(r.est)}</text></g>`;
  }).join("");
  const zero = o.zero === undefined ? "" : `<line class="zero" x1="${x(o.zero)}" x2="${x(o.zero)}" y1="4" y2="${h - 40}"/>`;
  return `<figure class="chart"><svg viewBox="0 0 ${W} ${h}" role="img" aria-label="${esc(o.axis)}: ${esc(rows.map((r) => `${r.label} ${o.fmt(r.est)}`).join(", "))}">
    ${zero}${body}
    <text class="tick" x="${L}" y="${h - 22}">${o.fmt(min)}</text><text class="tick" x="${W - R}" y="${h - 22}" text-anchor="end">${o.fmt(max)}</text>
    <text class="tick" x="${W / 2}" y="${h - 4}" text-anchor="middle">${esc(o.axis)}</text></svg></figure>`;
}

/** Manhattan-style bars with an optional reference line. */
export function manhattan(values: number[], o: { ref?: number; label: string; highlight?: (i: number) => boolean; names?: string[] }): string {
  const W = narrow() ? 360 : 640, H = 200, max = Math.max(...values, o.ref ?? 0) * 1.05 || 1;
  const bw = (W - 40) / values.length;
  const bars = values.map((v, i) => `<rect class="bar${o.highlight?.(i) ? " hot" : ""}" x="${30 + i * bw + 1}" y="${H - 24 - (v / max) * (H - 40)}" width="${Math.max(1, bw - 2)}" height="${(v / max) * (H - 40)}"><title>${o.names?.[i] ?? ""} ${v.toFixed(1)}</title></rect>`).join("");
  const ry = o.ref === undefined ? 0 : H - 24 - (o.ref / max) * (H - 40);
  return `<figure class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.label)}">
    ${bars}${o.ref === undefined ? "" : `<line class="zero" x1="30" x2="${W - 10}" y1="${ry}" y2="${ry}"/><text class="tick" x="2" y="${ry + 4}">${o.ref.toFixed(0)}</text>`}
    <text class="tick" x="2" y="14">${max.toFixed(0)}</text><text class="tick" x="${W / 2}" y="${H - 6}" text-anchor="middle">${esc(o.label)}</text></svg></figure>`;
}

export interface Series { name: string; y: (number | null)[]; lo?: number[]; hi?: number[]; cls: string }

export function lines(xs: (string | number)[], series: Series[], label: string): string {
  const W = narrow() ? 360 : 640, H = 260, L = 44, B = 40;
  const all = series.flatMap((s) => [...s.y.filter((v): v is number => v !== null), ...(s.lo ?? []), ...(s.hi ?? [])]);
  const min = Math.min(...all), max = Math.max(...all), span = max - min || 1;
  const x = (i: number) => L + (i * (W - L - 16)) / Math.max(1, xs.length - 1);
  const y = (v: number) => H - B - ((v - min) / span) * (H - B - 16);
  const paths = series.map((s) => {
    const band = s.lo && s.hi ? `<path class="band ${s.cls}" d="M${s.hi.map((v, i) => `${x(i)},${y(v)}`).join("L")}L${s.lo.map((v, i) => `${x(i)},${y(v)}`).reverse().join("L")}Z"/>` : "";
    let d = "", pen = false;
    s.y.forEach((v, i) => { if (v === null) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i)},${y(v)}`; pen = true; });
    return `${band}<path class="line ${s.cls}" d="${d}"/>${s.y.map((v, i) => v === null ? "" : `<circle class="pt ${s.cls}" cx="${x(i)}" cy="${y(v)}" r="3"><title>${s.name} ${xs[i]}: ${v.toFixed(1)}</title></circle>`).join("")}`;
  }).join("");
  const every = Math.ceil(xs.length / (W < 640 ? 4 : 8));
  return `<figure class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">
    <text class="tick" x="2" y="${y(max) + 4}">${max.toFixed(0)}</text><text class="tick" x="2" y="${y(min) + 4}">${min.toFixed(0)}</text>
    ${paths}${xs.map((v, i) => i % every ? "" : `<text class="tick" x="${x(i)}" y="${H - 22}" text-anchor="${i === 0 ? "start" : i === xs.length - 1 ? "end" : "middle"}">${v}</text>`).join("")}
    <text class="tick" x="${W / 2}" y="${H - 4}" text-anchor="middle">${esc(label)}</text></svg>
    <figcaption>${series.map((s) => `<span class="key ${s.cls}">${esc(s.name)}</span>`).join(" ")}</figcaption></figure>`;
}

/** A text box with suggestions that calls back with the chosen item. */
export function picker<T extends { name: string }>(label: string, items: T[], initial: T, onPick: (t: T) => void): HTMLElement {
  const id = `p${Math.random().toString(36).slice(2, 8)}`;
  const node = el(`<label class="field">${label}
    <input list="${id}" value="${esc(initial.name)}" autocomplete="off">
    <datalist id="${id}">${items.map((i) => `<option value="${esc(i.name)}">`).join("")}</datalist></label>`);
  const input = node.querySelector("input")!;
  input.addEventListener("focus", () => input.select());
  input.addEventListener("change", () => {
    const q = input.value.trim().toLowerCase();
    if (!q) return;
    const hit = items.find((i) => i.name.toLowerCase() === q) ?? items.find((i) => i.name.toLowerCase().includes(q));
    if (hit) { input.value = hit.name; onPick(hit); }
  });
  return node;
}

export function select(label: string, options: [string, string][], value: string, onChange: (v: string) => void): HTMLElement {
  const node = el(`<label class="field">${label}<select>${options.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("")}</select></label>`);
  const s = node.querySelector("select")!;
  s.value = value;
  s.addEventListener("change", () => onChange(s.value));
  return node;
}
