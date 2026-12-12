import { load, type Meta } from "../data";
import { FMT, FORMATS, inFormat, LABEL } from "../format";
import { bowlingTypes, COLUMN, findPlayers, LEFT_ARM, matchupClaim, readClaim, searchList, type PlayerClaims, type PlayerIndex, type Reading, type SearchPlayer } from "../claims";
import { count, COVERAGE, say, verdictMeans } from "../plain";
import type { Label } from "../stats";
import { decision, el, esc, intervals, select, tag } from "../ui";
import { CLAIMS } from "./cases";

/** Claims that can be asked of one person. 7 is about the league and 8 about grounds. */
const PERSONAL = [1, 2, 3, 4, 5, 6];
const SHORT: Record<Label, string> = { strong: "Strong", some: "Some", myth: "Myth", cant_tell: "Can't tell", not_enough: "Too few" };
const labelOf = (f: string) => FORMATS.find(([id]) => id === f)![1];

const index = () => load<PlayerIndex>("players.json", "");
let listPromise: Promise<SearchPlayer[]> | undefined;

function players(): Promise<SearchPlayer[]> {
  listPromise ??= index().then((i) => searchList(i, FMT));
  listPromise.catch(() => (listPromise = undefined));
  return listPromise;
}

/** A search form with suggestions, over every format. The list is only fetched once someone starts to use it. */
export function searchBox(idSuffix: string): HTMLElement {
  const node = el(`<form class="search" role="search">
    <input type="search" list="players-${idSuffix}" placeholder="Search a player" aria-label="Search a player" autocomplete="off">
    <datalist id="players-${idSuffix}"></datalist>
    <button type="submit">Check</button>
    <span class="miss" role="status"></span></form>`);
  const input = node.querySelector("input")!, options = node.querySelector("datalist")!, miss = node.querySelector(".miss")!;
  let list: SearchPlayer[] | undefined;
  const fill = async () => {
    if (list) return list;
    list = await players();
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
      miss.textContent = found.length || !input.value.trim() ? "" : "No player by that name in any format here.";
      if (found.length === 1) open(found[0]);
      else if (found.length) {
        miss.textContent = found.length > 8 ? `${found.length} players match. The first eight:` : "Which one?";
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
  const who = await index();
  const entry = id ? who[id] : undefined;
  const root = el(`<div class="player"><p class="fileno">Player check</p><h1></h1><div class="slot"></div></div>`);
  const title = root.querySelector("h1")!, slot = root.querySelector(".slot")!;
  slot.append(searchBox("page"));

  if (!id || !entry) {
    title.textContent = "Check a player";
    slot.append(el(`<div><p class="lede">Search for any man in this data, from the IPL, T20 internationals, ODIs or Tests, then see which claims hold for him.</p>
      <p class="fine">${COVERAGE}</p>
      ${id ? `<p>That link does not match a player here.</p>` : ""}
      <p class="fine">Expect a lot of "can't tell" and "not enough balls". One player's record is small, and because you can look up
      anybody, each test has to clear a bar set for checking all of them at once.</p></div>`));
    return root;
  }

  const [short, full, balls] = entry;
  const name = full ?? short;
  const played = FORMATS.map(([f]) => f).filter((f) => f in balls);
  const loaded: Record<string, { d: PlayerClaims; cases: number[] }> = {};
  await Promise.all(played.map(async (f) => {
    try {
      const [d, m] = await Promise.all([load<PlayerClaims>("player_claims.json", f), load<Meta>("meta.json", f)]);
      loaded[f] = { d, cases: m.cases };
    } catch (e) {
      if (f === FMT) throw e; // the other columns can say they did not load; this one is the page
      console.error(e);
    }
  }));

  title.textContent = name;
  root.querySelector(".fileno")!.textContent = ["Player check", ...(short === name ? [] : [short]), LABEL].join(" · ");
  let style = LEFT_ARM;
  let current = Math.min(8, Math.max(1, Number(claimArg) || 1));
  const about: Record<number, string> = { 3: "His boundaries come in bunches.", 5: "He owns the death overs.", 6: "He freezes when the rate climbs." };
  const claimText = (n: number) => (n === 1 ? matchupClaim(style) : about[n] ? `“${about[n]}”` : CLAIMS[n - 1]);
  const read = (f: string, n: number): Reading | null => {
    const x = loaded[f];
    return x ? readClaim(n, name, x.d.players[id], x.d, { id: f, label: labelOf(f), cases: x.cases }, style) : null;
  };

  const cell = (f: string, n: number) => {
    if (!played.includes(f)) return `<span class="none">No record</span>`;
    const r = read(f, n);
    if (!r) return `<span class="none">Did not load</span>`;
    if (r.na) return `<span class="none">${r.na}</span>`;
    const inside = `<span class="sr">${claimText(n)} in ${labelOf(f)}: </span><span class="tag ${r.v}">${SHORT[r.v]}</span>`;
    return f === FMT
      ? `<button type="button" class="cell" data-n="${n}" aria-pressed="${current === n}">${inside}</button>`
      : `<a class="cell" href="${inFormat(f, `#/player/${id}/${n}`)}">${inside}</a>`;
  };

  const grid = el(`<div class="formats-table"></div>`);
  const drawGrid = () => {
    grid.innerHTML = `<table class="grid"><thead><tr><th scope="col">Claim</th>${FORMATS.map(([f, l]) =>
      `<th scope="col"${f === FMT ? ' class="here"' : ""}><a href="${inFormat(f, `#/player/${id}`)}" title="${l}">${COLUMN[f]}</a></th>`).join("")}</tr></thead>
      <tbody>${PERSONAL.map((n) => `<tr${current === n ? ' class="on"' : ""}><th scope="row"><button type="button" class="claim" data-n="${n}" aria-pressed="${current === n}">${claimText(n)}</button></th>
        ${FORMATS.map(([f]) => `<td data-label="${COLUMN[f]}"${f === FMT ? ' class="here"' : ""}>${cell(f, n)}</td>`).join("")}</tr>`).join("")}</tbody></table>
      <p class="fine"><b>Strong</b> or <b>Some</b>: the data back it. <b>Myth</b>: any effect that way is too small to matter. <b>Can't tell</b>: could go either way. <b>Too few</b>: not enough balls.</p>
      ${FORMATS.every(([f]) => played.includes(f)) ? "" : `<p class="fine"><b>No record</b> means no matches of his are in this data, not that he never played. ${COVERAGE}</p>`}`;
  };

  const detail = el(`<div class="detail" aria-live="polite"></div>`);

  const plain = (r: Reading | null) => {
    const asked = played.flatMap((f) => PERSONAL.map((n) => read(f, n))).filter((x): x is Reading => !!x && !x.na);
    const backed = asked.filter((x) => x.v === "strong" || x.v === "some").length;
    const open = asked.filter((x) => x.v === "cant_tell" || x.v === "not_enough").length;
    say(root, `<p><b>Across formats:</b> ${esc(name)} has ${count(asked.length, "answer", "answers")} in the table: ${backed} backing a claim, ${asked.length - backed - open} saying myth, and ${open} that cannot be decided.</p>
      ${r && !r.na ? `<p><b>Selected, in ${LABEL}:</b> ${claimText(current)} ${verdictMeans(r.v, r.opp)}</p>` : ""}`);
  };

  const drawDetail = () => {
    detail.replaceChildren();
    if (!played.includes(FMT)) {
      detail.append(el(`<p class="why">${esc(name)} has no ${LABEL} record here. Tap a result in another column of the table.</p>`));
      plain(null);
      return;
    }
    const { d, cases } = loaded[FMT];
    const r = read(FMT, current);
    plain(r);
    if (!r) {
      detail.append(el(`<div><h2>${CLAIMS[current - 1]}</h2><p>This one is about ${current === 7 ? "the IPL before and after a rule change" : "a ground, not a player"},
        so there is nothing to check for ${esc(name)}. <a href="#/case/${current}">Read case file ${current}</a>.</p></div>`));
      return;
    }
    if (current === 1) {
      detail.append(el(`<div class="pick"></div>`));
      detail.firstElementChild!.append(select("Type of bowling", bowlingTypes(d.styles).map((s) => [s, s]), style, (v) => { style = v; drawGrid(); drawDetail(); }));
    }
    detail.append(r.na ? el(`<p class="why">${esc(r.why)}</p>`) : decision(r.v, claimText(current), esc(r.why)));
    if (r.v === "myth" || r.measures.some((m) => m.v === "myth")) detail.append(el(`<p class="fine">On a player page "looks like a myth" runs one way only: it covers both "about average" and "clearly the opposite".</p>`));
    for (const m of r.measures) {
      detail.append(el(`<section class="measure"><h3>${m.title} ${m.v === "not_enough" ? "" : tag(m.v)}</h3><p>${esc(m.text)}</p>
        ${m.chart ? intervals([{ label: short, est: m.chart.est, lo: m.chart.lo, hi: m.chart.hi, mark: d.meaningful[m.chart.bar] }], { zero: 0, fmt: m.chart.fmt, axis: m.chart.axis }) + `<p class="fine">Red tick: the smallest effect worth caring about. The line is a wide range on purpose, set for checking every player at once.</p>` : ""}</section>`));
    }
    if (cases.includes(current)) detail.insertAdjacentHTML("beforeend", `${context(d, current)}<p><a href="#/case/${current}">How this claim was tested</a></p>`);
  };

  const context = (d: PlayerClaims, n: number) => {
    const commas = (x: number) => x.toLocaleString("en-US");
    if (n === 1) {
      const out = d.tested["1_out"], sr = d.tested["1_sr"];
      return `<p class="fine">For comparison, across every batter and bowling type with enough record in ${LABEL} (${commas(out[0])} pairs): ${out[1]} ${out[1] === 1 ? "shows" : "show"} the weakness on getting out. On scoring, ${sr[1]} ${sr[1] === 1 ? "is" : "are"} clearly slower and ${sr[2]} clearly quicker.</p>`;
    }
    const keys: Record<number, string> = { 2: "2_sr", 3: "3_rate", 5: "5_runs", 6: "6_sr" };
    const t = d.tested[keys[n]];
    if (!t) return "";
    return `<p class="fine">For comparison: of ${commas(t[0])} ${n === 5 ? "bowlers" : "batters"} tested, ${t[1]} ${t[1] === 1 ? "backs" : "back"} the claim and ${t[2]} ${t[2] === 1 ? "goes" : "go"} clearly the other way.</p>`;
  };

  grid.addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest("button");
    if (!b) return; // links to other formats load that format
    current = Number(b.dataset.n);
    // keep the address shareable without reloading the page
    history.replaceState(null, "", `#/player/${id}/${current}`);
    window.dispatchEvent(new Event("urlchanged"));
    drawGrid();
    drawDetail();
    grid.querySelector<HTMLButtonElement>(`button.${b.className}[data-n="${current}"]`)?.focus({ preventScroll: true });
    detail.scrollIntoView({ block: "start" });
  });

  drawGrid();
  drawDetail();
  slot.append(el(`<h2>Every format, side by side</h2>`), el(`<p class="fine">Each format is tested on its own, so the same player can come out differently in each. Tap a result to see why.</p>`), grid,
    el(`<p class="fine">Claims 7 and 8 are about the whole league and about grounds, so they cannot be asked of one person.</p>`), detail);
  // a link to one claim opens at that claim, below the table
  if (claimArg) root.dataset.jump = ".detail";
  return root;
}
