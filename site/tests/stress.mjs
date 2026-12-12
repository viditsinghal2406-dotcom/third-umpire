// Uses every control on every page, in every format, on a few screen shapes, and reports anything that looks broken.
import { chromium } from "playwright";

const base = process.argv[2] ?? "http://localhost:4199/";
const sizes = [[320, 568], [844, 390], [1366, 768]];
const formats = ["ipl", "t20i", "odi", "test"];
const routes = ["", "explorer", "h2h", "fooled", "player", "player/ba607b88", "player/462411b3", "player/nope",
  ...[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `case/${n}`), ...[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `player/ba607b88/${n}`),
  "player/462411b3/5", "player/462411b3/4", "player/5f547c8b", "player/78adc879/5", "player/348195ea/1"];
const found = new Map();
const report = (what, where) => { const l = found.get(what) ?? []; if (l.length < 3) l.push(where); found.set(what, l); };

const audit = () => {
  const out = [];
  if (document.documentElement.scrollWidth - innerWidth > 0) {
    const wide = [...document.querySelectorAll("body *")].filter((e) => e.getBoundingClientRect().right > innerWidth + 1).pop();
    out.push(`sideways scroll (${wide?.tagName}.${wide?.getAttribute("class")})`);
  }
  const bad = document.body.innerText.match(/.{0,40}(\bNaN\b|undefined|Infinity|\[object|\bnull\b).{0,30}/);
  if (bad) out.push(`bad text: ${bad[0].replace(/\s+/g, " ")}`);
  const grammar = document.body.innerText.match(/.{0,40}(?<![\d.,×])\b1 (balls|times|batters|bowlers|grounds|answers|show|back|go|stand|are|say)\b.{0,30}/);
  if (grammar) out.push(`singular/plural: ${grammar[0].replace(/\s+/g, " ")}`);
  if (document.querySelector("#explain") && !document.querySelector("#explain").textContent.trim()) out.push("explanation column is empty");
  for (const svg of document.querySelectorAll("#page svg")) {
    const box = svg.getBoundingClientRect();
    if (!box.width) continue;
    if (svg.outerHTML.match(/="[^"]*(NaN|Infinity|undefined)/)) out.push("NaN in a drawing");
    const texts = [...svg.querySelectorAll("text")].map((t) => [t.textContent, t.getBoundingClientRect()]).filter(([s]) => s);
    for (const [s, r] of texts) if (r.left < box.left - 2 || r.right > box.right + 2) out.push(`clipped chart text: ${s}`);
    for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
      const a = texts[i][1], b = texts[j][1];
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 4)
        out.push(`overlapping chart text: "${texts[i][0]}" / "${texts[j][0]}"`);
    }
  }
  // text cut off inside its own box
  for (const e of document.querySelectorAll("#page button, #page .tag, #page select"))
    if (e.tagName !== "SELECT" && e.clientWidth && e.scrollWidth > e.clientWidth + 2) out.push(`cut off: ${e.textContent.slice(0, 40)}`);
  return out;
};

const browser = await chromium.launch();
for (const [width, height] of sizes) for (const f of formats) {
  const page = await browser.newPage({ viewport: { width, height }, reducedMotion: "reduce" });
  let where = "";
  page.on("pageerror", (e) => report(`script error: ${e.message}`, where));
  page.on("console", (m) => m.type() === "error" && report(`console: ${m.text().slice(0, 150)}`, where));
  page.on("response", (r) => r.status() >= 400 && report(`HTTP ${r.status()} ${new URL(r.url()).pathname}`, where));
  const check = async (step) => { await page.waitForTimeout(30); for (const p of await page.evaluate(audit)) report(p, `${width}x${height} ${where} ${step}`); };
  for (const r of routes) {
    where = `${f} #/${r}`;
    await page.goto("about:blank");
    await page.goto(`${base}${f === "ipl" ? "" : `?f=${f}`}#/${r}`, { waitUntil: "networkidle" });
    await page.waitForSelector("#page h1", { timeout: 8000 }).catch(() => report("page never appeared", where));
    await check("load");
    const nav = r.split("/")[0];
    if (["explorer", "h2h", "player", "fooled"].includes(nav) && !(await page.locator(`nav a[aria-current][href="#/${nav}"]`).count())) report("menu does not show which page you are on", where);
    if (width === 844) continue; // controls are used on the narrowest and the widest shape
    const n = await page.locator("#page select").count();
    for (let i = 0; i < n; i++) {
      const s = page.locator("#page select").nth(i);
      if (!(await s.count()) || (await s.isDisabled())) continue;
      const values = await s.locator("option").evaluateAll((os) => os.map((o) => o.value));
      for (const v of [...new Set([values[1], values.at(-1), values[Math.floor(values.length / 2)], values[0]])].filter((v) => v !== undefined)) {
        if (!(await page.locator("#page select").nth(i).count()) || (await page.locator("#page select").nth(i).isDisabled())) break;
        await page.locator("#page select").nth(i).selectOption(v);
        await check(`select ${i}=${v}`);
      }
    }
    for (const range of await page.locator("#page input[type=range]").all())
      for (const v of await range.evaluate((e) => [e.min, e.max])) { await range.fill(String(v)); await check(`slider=${v}`); }
    const buttons = Math.min(10, await page.locator("#page button:visible").count());
    for (let i = 0; i < buttons; i++) {
      const b = page.locator("#page button:visible").nth(i);
      if (!(await b.count())) break;
      await b.click(); await check(`button ${i}`);
    }
    const pickers = await page.locator("#page input[list]").count();
    for (let i = 0; i < pickers; i++) for (const q of ["zzzz", "a", "sharma"]) {
      const p = page.locator("#page input[list]").nth(i);
      if (!(await p.count())) break;
      await p.fill(q); await p.press("Enter"); await p.blur().catch(() => {}); await check(`picker ${i}="${q}"`);
    }
    for (const q of ["zzzz", "a", "kohli"]) {
      const s = page.locator("input[type=search]:visible").first();
      if (!(await s.count())) break;
      await s.fill(q); await check(`search typed ${q}`); await s.press("Enter"); await check(`search sent ${q}`);
    }
  }
  console.log("done", width, height, f);
  await page.close();
}
await browser.close();
console.log(`\n${found.size} kinds of problem`);
for (const [what, where] of found) console.log(`- ${what}\n    ${where.join("\n    ")}`);
