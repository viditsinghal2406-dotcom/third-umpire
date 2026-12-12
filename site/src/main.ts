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

const page = document.getElementById("page")!;
let turn = 0;

async function route() {
  const mine = ++turn;
  const [name, arg, claim] = location.hash.replace(/^#\//, "").split("/");
  document.body.dataset.route = name || "home";
  document.querySelector(".formats")!.innerHTML = "Format: " + FORMATS.map(([id, label]) =>
    `<a href="${inFormat(id, location.hash || "#/")}"${id === FMT ? ' aria-current="true"' : ""}>${label}</a>`).join(" ");
  const view = document.createElement("div");
  view.innerHTML = `<p class="loading">Rolling the tape…</p>`;
  page.replaceChildren(view);
  try {
    const meta = await load<Meta>("meta.json");
    document.getElementById("asof")!.textContent =
      `Showing ${meta.label}: ${meta.matches.toLocaleString("en-US")} matches, ${meta.first_date} to ${meta.last_date}.`;
    const make = name === "explorer" ? explorer(meta) : name === "h2h" ? h2h(meta)
      : name === "player" ? playerPage(meta, arg, claim)
      : name === "case" ? casePage(meta, Number(arg)) : name === "fooled" ? fooled(meta) : home(meta);
    const node = await make;
    if (mine !== turn) return;
    view.replaceChildren(node);
    const h = view.querySelector("h1");
    document.title = h && name ? `${h.textContent} · Third Umpire` : "Third Umpire: cricket claims, checked ball by ball";
  } catch (e) {
    console.error(e);
    if (mine === turn) view.innerHTML = `<p class="loading">The replay did not load. Check your connection and refresh.</p>`;
  }
  window.scrollTo(0, 0);
}

for (const a of document.querySelectorAll<HTMLAnchorElement>("nav a")) {
  addEventListener("hashchange", () => a.toggleAttribute("aria-current", a.hash === location.hash));
}
addEventListener("hashchange", route);
route();

load<Meta>("meta.json").then((meta) => document.querySelector(".masthead")!.append(searchBox(meta, "top")))
  .catch((e) => console.error(e));
