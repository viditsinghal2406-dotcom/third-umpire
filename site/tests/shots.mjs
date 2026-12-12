// Visit every page at desktop and phone width; fail on console errors or sideways scrolling.
import { mkdirSync } from "node:fs";
import { chromium } from "playwright";

const base = process.argv[2] ?? "http://localhost:4199/";
const routes = ["", "explorer", "h2h", "case/1", "case/2", "case/3", "case/4", "case/5", "case/6", "case/7", "case/8", "fooled",
  "player", "player/ba607b88", "player/462411b3/5", "player/9d430b40/6", "player/03a83c50/3", "player/ba607b88/7", "player/nope"];
// the same pages in every other format, plus players who exist there
const pages = routes.map((r) => ["ipl", r]);
for (const f of ["t20i", "odi", "test"])
  for (const r of ["", "explorer", "h2h", "case/1", "case/2", "case/3", "case/4", "case/5", "case/6", "case/8", "fooled",
    "player", "player/ba607b88", "player/ba607b88/2", "player/ba607b88/4", "player/462411b3/1", "player/nope"]) pages.push([f, r]);
mkdirSync("screenshots", { recursive: true });
const browser = await chromium.launch();
let bad = 0;
for (const [name, viewport] of [["desktop", { width: 1280, height: 800 }], ["mobile", { width: 390, height: 800 }]]) {
  const page = await browser.newPage({ viewport, reducedMotion: "reduce" });
  const errors = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(String(e)));
  for (const [fmt, r] of pages) {
    errors.length = 0;
    await page.goto(`${base}${fmt === "ipl" ? "" : `?f=${fmt}`}#/${r}`, { waitUntil: "networkidle" });
    await page.waitForSelector("#page h1");
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    const nan = await page.evaluate(() => /NaN|undefined|Infinity/.test(document.getElementById("page").innerHTML));
    await page.screenshot({ path: `screenshots/${name}-${fmt}-${r.replaceAll("/", "") || "home"}.png`, fullPage: true });
    if (errors.length || overflow > 0 || nan) bad++;
    const clipped = await page.evaluate(() => [...document.querySelectorAll("#page .chart svg")].filter((svg) => svg.getBoundingClientRect().width).flatMap((svg) => {
      const box = svg.getBoundingClientRect();
      return [...svg.querySelectorAll("text")].filter((t) => { const r = t.getBoundingClientRect(); return r.left < box.left - 2 || r.right > box.right + 2; }).map((t) => t.textContent);
    }));
    if (clipped.length) console.log(name, fmt, r || "home", "CLIPPED", JSON.stringify([...new Set(clipped)].slice(0, 4)));
    console.log(name, fmt, r || "home", errors.length ? `ERRORS ${errors.join(" | ")}` : "ok", overflow > 0 ? `OVERFLOW ${overflow}px` : "", nan ? "NaN/undefined in page" : "");
  }
  await page.close();
}
await browser.close();
process.exit(bad ? 1 : 0);
