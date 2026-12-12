import "@fontsource/barlow-condensed/600.css";
import "@fontsource/barlow-condensed/700.css";
import "@fontsource/newsreader/400.css";
import "@fontsource/newsreader/400-italic.css";
import "@fontsource/newsreader/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/600.css";
import "./style.css";
import { FMT, FORMATS, inFormat } from "./format";
import { load, type Meta } from "./data";
import { home } from "./pages/home";
import { explorer } from "./pages/explorer";
import { h2h } from "./pages/h2h";
import { casePage } from "./pages/cases";
import { fooled } from "./pages/fooled";
import { playerPage, searchBox } from "./pages/player";
import { guideHtml } from "./plain";

const page = document.getElementById("page")!;
const explain = document.getElementById("explain")!;
let turn = 0;

// The explanation is open where there is room for it, and one tap away on a phone.
const drawer = explain.closest("details")!;
const roomy = matchMedia("(min-width: 561px) and (min-height: 501px)");
const beside = matchMedia("(min-width: 1000px)");
const fit = () => (drawer.open = beside.matches || roomy.matches);
roomy.addEventListener("change", fit);
beside.addEventListener("change", fit);
fit();

const tellNow = (from: HTMLElement) => {
  const now = explain.querySelector(".now");
  if (now && from.dataset.now) now.innerHTML = `<h3>What it says now</h3>${from.dataset.now}`;
};
page.addEventListener("plain", (e) => tellNow(e.target as HTMLElement));

// format links keep you on the same page, so they follow the address even when it changes quietly
function drawFormats() {
  document.querySelector(".formats")!.innerHTML = "Format: " + FORMATS.map(([id, label]) =>
    `<a href="${inFormat(id, location.hash || "#/")}"${id === FMT ? ' aria-current="true"' : ""}>${label}</a>`).join(" ");
}
addEventListener("urlchanged", drawFormats);

async function route() {
  const mine = ++turn;
  const [name, arg, claim] = location.hash.replace(/^#\//, "").split("/");
  document.body.dataset.route = name || "home";
  drawFormats();
  const section = `#/${name === "case" ? "" : name ?? ""}`;
  for (const a of document.querySelectorAll<HTMLAnchorElement>("nav a")) a.toggleAttribute("aria-current", a.hash === section);
  explain.replaceChildren();
  const view = document.createElement("div");
  view.innerHTML = `<p class="loading">Rolling the tape…</p>`;
  page.replaceChildren(view);
  try {
    const meta = await load<Meta>("meta.json");
    document.getElementById("asof")!.textContent =
      `Showing ${meta.label}: ${meta.matches.toLocaleString("en-US")} matches, ${meta.first_date} to ${meta.last_date}.`;
    if (mine !== turn) return;
    explain.innerHTML = guideHtml(name ?? "", arg, meta);
    const make = name === "explorer" ? explorer(meta) : name === "h2h" ? h2h(meta)
      : name === "player" ? playerPage(meta, arg, claim)
      : name === "case" ? casePage(meta, Number(arg)) : name === "fooled" ? fooled(meta) : home(meta);
    const node = await make;
    if (mine !== turn) return;
    view.replaceChildren(node);
    tellNow(node);
    const h = view.querySelector("h1");
    document.title = h && name ? `${h.textContent} · Third Umpire` : "Third Umpire: cricket claims, checked ball by ball";
  } catch (e) {
    console.error(e);
    if (mine === turn) view.innerHTML = `<p class="loading">The replay did not load. Check your connection and refresh.</p>`;
  }
  window.scrollTo(0, 0);
  const jump = view.querySelector<HTMLElement>("[data-jump]");
  if (jump && mine === turn) jump.querySelector(jump.dataset.jump!)?.scrollIntoView({ block: "start" });
}

addEventListener("hashchange", route);
route();

document.querySelector(".masthead")!.append(searchBox("top"));
