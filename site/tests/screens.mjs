// Phones both ways up, tablets and large screens: no sideways scrolling, and charts redraw when a phone is turned.
import { chromium } from "playwright";

const base = process.argv[2] ?? "http://localhost:4199/";
const sizes = [["small phone", 320, 568], ["phone", 390, 844], ["phone sideways", 844, 390], ["small phone sideways", 568, 320],
  ["tablet", 768, 1024], ["tablet sideways", 1024, 768], ["laptop", 1366, 768], ["large", 1920, 1080], ["very large", 2560, 1440]];
const routes = ["", "explorer", "h2h", "case/1", "case/5", "case/7", "fooled", "player/ba607b88/1"];
const browser = await chromium.launch();
let bad = 0;
for (const [name, width, height] of sizes) {
  const page = await browser.newPage({ viewport: { width, height }, reducedMotion: "reduce" });
  const problems = [];
  for (const r of routes) {
    await page.goto(`${base}#/${r}`, { waitUntil: "networkidle" });
    await page.waitForSelector("#page h1");
    const m = await page.evaluate(() => {
      const text = [...document.querySelectorAll("#page .chart svg")].filter((s) => s.getBoundingClientRect().width).map((s) => {
        const scale = s.getBoundingClientRect().width / s.viewBox.baseVal.width;
        return 12 * scale;
      });
      return { over: document.documentElement.scrollWidth - innerWidth, small: text.length ? Math.min(...text) : 12,
        big: text.length ? Math.max(...text) : 12, main: document.querySelector("main").getBoundingClientRect().width };
    });
    if (m.over > 0) problems.push(`${r || "home"}: overflow ${m.over}px`);
    if (m.small < 9 || m.big > 21) problems.push(`${r || "home"}: chart text ${m.small.toFixed(1)}-${m.big.toFixed(1)}px`);
    if (r === "") await page.screenshot({ path: `screenshots/size-${width}x${height}.png` });
  }
  bad += problems.length;
  console.log(name, `${width}x${height}`, problems.join(" | ") || "ok");
  await page.close();
}
// turning the phone while a page is open
const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
await page.goto(`${base}#/case/2`, { waitUntil: "networkidle" });
const box = () => page.locator("#page .chart svg:visible").first().getAttribute("viewBox");
const before = await box();
await page.setViewportSize({ width: 844, height: 390 });
await page.waitForTimeout(800);
const after = await box();
console.log("rotation redraws charts:", before, "->", after, before === after ? "NO" : "yes");
await browser.close();
process.exit(bad || before === after ? 1 : 0);
