import { load, type Meta } from "../data";
import { FMT, FORMATS, inFormat, IPL, LABEL } from "../format";
import { boundary, chase, death, dots, findPlayers, bowlingTypes, LEFT_ARM, matchup, matchupClaim, nineties, searchList, type PlayerClaims, type Reading, type SearchPlayer } from "../claims";
import { decision, el, esc, intervals, select, tag } from "../ui";
import { CLAIMS } from "./cases";

let listPromise: Promise<SearchPlayer[]> | undefined;

function players(meta: Meta): Promise<SearchPlayer[]> {
  listPromise ??= load<PlayerClaims>("player_claims.json").then((d) =>
    searchList(d, new Map(meta.players.map((p) => [p.id, (p.bat ?? 0) + (p.bowl ?? 0)]))));
  listPromise.catch(() => (listPromise = undefined));
  return listPromise;
}

/** A search form with suggestions. The full list is only fetched once someone starts to use it. */
export function searchBox(meta: Meta, idSuffix: string): HTMLElement {
  const node = el(`<form class="search" role="search">
    <input type="search" list="players-${idSuffix}" placeholder="Search a player" aria-label="Search a player" autocomplete="off">
    <datalist id="players-${idSuffix}"></datalist>
    <button type="submit">Check</button>
    <span class="miss" role="status"></span></form>`);
  const input = node.querySelector("input")!, options = node.querySelector("datalist")!, miss = node.querySelector(".miss")!;
  let list: SearchPlayer[] | undefined;
  const fill = async () => {
    if (list) return list;
    list = await players(meta);
    options.innerHTML = list.map((p) => `<option value="${esc(p.name)}">`).join("");
    return list;
  };
  const open = (p: SearchPlayer) => {
    input.value = "";
    miss.textContent = "";
    input.blur();
    location.hash = `#/player/${p.id}`;
  };
  const go = async () => {
    try {
      const found = findPlayers(await fill(), input.value);
      miss.textContent = found.length || !input.value.trim() ? "" : `No player by that name in ${IPL ? "the IPL" : LABEL}. Try another format.`;
      if (found.length === 1) open(found[0]);
      else if (found.length) {
        miss.textContent = found.length > 8 ? `${found.length} players match. The busiest eight:` : "Which one?";
        for (const p of found.slice(0, 8)) {
          const b = el(`<button type="button" class="link">${esc(p.name)}</button>`);
          b.addEventListener("click", () => open(p));
          miss.append(b);
        }
      }
    } catch (e) {
      console.error(e);
      miss.textContent = "The player list did not load.";
    }
  };
  input.addEventListener("focus", () => void fill().catch(() => {}));
  input.addEventListener("input", () => { miss.textContent = ""; });
  // picking a suggestion fires an input event without a typed-character type
  input.addEventListener("input", (e) => {
    const type = (e as InputEvent).inputType;
    if ((!type || type === "insertReplacementText") && list?.some((p) => p.name === input.value)) void go();
  });
  node.addEventListener("submit", (e) => { e.preventDefault(); void go(); });
  return node;
}

export async function playerPage(meta: Meta, id: string | undefined, claimArg: string | undefined): Promise<HTMLElement> {
  const d = await load<PlayerClaims>("player_claims.json");
  const who = id ? d.players[id] : undefined;
  const root = el(`<div class="player"><p class="fileno">Player check</p><h1></h1><div class="slot"></div></div>`);
  const title = root.querySelector("h1")!, slot = root.querySelector(".slot")!;
  slot.append(searchBox(meta, "page"));

  if (!id || !who) {
    title.textContent = "Check a player";
    slot.append(el(`<div><p class="lede">Search for anyone who has played in ${IPL ? "the IPL" : `men's ${LABEL}`}, then pick a claim to see whether it holds for them.</p>
      ${id ? `<p>That player has no record in ${LABEL}. ${FORMATS.filter(([f]) => f !== FMT).map(([f, l]) => `<a href="${inFormat(f, `#/player/${id}`)}">Try ${l}</a>`).join(" · ")}</p>` : ""}
      <p class="fine">Expect a lot of "can't tell" and "not enough balls". One player's record is small, and because you can look up
      anybody, each test has to clear a bar set for checking all of them at once.</p></div>`));
    return root;
  }

  const [short, full] = d.names[id];
  const name = full ?? short;
  title.textContent = name;
  let style = LEFT_ARM;
  const about: Record<number, string> = { 3: "His boundaries come in bunches.", 5: "He owns the death overs.", 6: "He freezes when the rate climbs." };
  const claimText = (n: number) => (n === 1 ? matchupClaim(style) : about[n] ? `\u201c${about[n]}\u201d` : CLAIMS[n - 1]);
  root.querySelector(".fileno")!.textContent = ["Player check", ...(short === name ? [] : [short]), LABEL].join(" \u00b7 ");
  slot.append(el(`<p class="fine">Same player in: ${FORMATS.filter(([f]) => f !== FMT).map(([f, l]) => `<a href="${inFormat(f, `#/player/${id}`)}">${l}</a>`).join(", ")}</p>`));
  let current = Math.min(8, Math.max(1, Number(claimArg) || 1));

  const read = (n: number): Reading | null => {
    if (!meta.cases.includes(n))
      return n === 7 ? null : { v: "not_enough", why: `This claim does not apply in ${LABEL}.`, measures: [], na: `Not in ${LABEL}` };
    if (n === 1) return matchup(name, who["1"], d.min, style);
    if (n === 2) return nineties(name, who["2"], d.min);
    if (n === 3) return boundary(name, who["3"], d.min);
    if (n === 4) return dots(name, who["4"], d.min);
    if (n === 5) return death(name, who["5"], d.min);
    if (n === 6) return chase(name, who["6"], d.min);
    return null;
  };

  const context = (n: number) => {
    const count = (x: number) => x.toLocaleString("en-US");
    if (n === 1) {
      const out = d.tested["1_out"], sr = d.tested["1_sr"];
      return `<p class="fine">For comparison, across every batter and bowling type with enough record in ${LABEL} (${count(out[0])} pairs): ${out[1]} show the weakness on getting out. On scoring, ${sr[1]} are clearly slower and ${sr[2]} clearly quicker.</p>`;
    }
    const keys: Record<number, string> = { 2: "2_sr", 3: "3_rate", 5: "5_runs", 6: "6_sr" };
    const t = d.tested[keys[n]];
    if (!t) return "";
    return `<p class="fine">For comparison: of ${count(t[0])} ${n === 5 ? "bowlers" : "batters"} tested, ${t[1]} back the claim and ${t[2]} go clearly the other way.</p>`;
  };

  const list = el(`<ol class="claims" aria-label="Claims"></ol>`);
  const detail = el(`<div class="detail" aria-live="polite"></div>`);

  const drawList = () => {
    list.innerHTML = CLAIMS.map((_, i) => {
      const r = read(i + 1), c = claimText(i + 1);
      return `<li><button type="button" data-n="${i + 1}" aria-pressed="${current === i + 1}"><span>${c}</span>${r && !r.na ? tag(r.v) : `<span class="tag">${r?.na ?? "Not about one player"}</span>`}</button></li>`;
    }).join("");
  };

  const drawDetail = () => {
    detail.replaceChildren();
    const r = read(current);
    if (!r) {
      detail.append(el(`<div><h2>${CLAIMS[current - 1]}</h2><p>This one is about ${current === 7 ? "the IPL before and after a rule change" : "a ground, not a player"},
        so there is nothing to check for ${esc(name)}. <a href="#/case/${current}">Read case file ${current}</a>.</p></div>`));
      return;
    }
    if (current === 1) {
      detail.append(el(`<div class="pick"></div>`));
      detail.firstElementChild!.append(select("Type of bowling", bowlingTypes(d.styles).map((s) => [s, s]), style, (v) => { style = v; drawList(); drawDetail(); }));
    }
    detail.append(r.na ? el(`<p class="why">${esc(r.why)}</p>`) : decision(r.v, claimText(current), esc(r.why)));
    if (r.v === "myth" || r.measures.some((m) => m.v === "myth")) detail.append(el(`<p class="fine">On a player page "looks like a myth" runs one way only: it covers both "about average" and "clearly the opposite".</p>`));
    for (const m of r.measures) {
      detail.append(el(`<section class="measure"><h3>${m.title} ${m.v === "not_enough" ? "" : tag(m.v)}</h3><p>${esc(m.text)}</p>
        ${m.chart ? intervals([{ label: short, est: m.chart.est, lo: m.chart.lo, hi: m.chart.hi, mark: d.meaningful[m.chart.bar] }], { zero: 0, fmt: m.chart.fmt, axis: m.chart.axis }) + `<p class="fine">Red tick: the smallest effect worth caring about. The line is a wide range on purpose, set for checking every player at once.</p>` : ""}</section>`));
    }
    detail.insertAdjacentHTML("beforeend", `${context(current)}<p><a href="#/case/${current}">How this claim was tested</a></p>`);
  };

  list.addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest("button");
    if (!b) return;
    current = Number(b.dataset.n);
    // keep the address shareable without reloading the page
    history.replaceState(null, "", `#/player/${id}/${current}`);
    drawList();
    drawDetail();
    list.querySelector<HTMLButtonElement>(`[data-n="${current}"]`)?.focus({ preventScroll: true });
    detail.scrollIntoView({ block: "start" });
  });

  drawList();
  drawDetail();
  slot.append(el(`<p>Pick a claim.</p>`), list, detail);
  return root;
}
