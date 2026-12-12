import type { Meta } from "../data";
import { IPL, LABEL } from "../format";
import { commas, el, tag } from "../ui";
import { summaries } from "./cases";
import { searchBox } from "./player";
import { COVERAGE, say } from "../plain";

export async function home(meta: Meta): Promise<HTMLElement> {
  const cases = await summaries(meta.cases);
  const count = ["", "", "", "", "Four", "Five", "Six", "Seven", "Eight"][cases.length];
  const tally = (...v: string[]) => cases.filter((c) => v.includes(c.verdict)).length;
  const backed = tally("strong", "some"), myths = tally("myth"), open = tally("cant_tell", "not_enough");
  const undecided = !open ? "" : ` For ${open === 1 ? "one of them" : `${open} of them`} the data cannot decide either way, and ${open === 1 ? "it is" : "those are"} marked that way.`;
  const page = el(`<div class="home">
    <h1>${count} things people say about cricket</h1>
    <p class="lede">I kept hearing these on commentary and from friends, stated as fact. So I went through
    ${commas(meta.balls)} ${IPL ? "IPL " : ""}deliveries to check them${IPL ? "" : ` in men's ${LABEL}`}.${undecided}</p>
    <h2>Check a player</h2>
    <p>Search any man in this data, from the IPL, T20 internationals, ODIs or Tests, and see his results in every format side by side.</p>
    <p class="fine">${COVERAGE}</p>
    <div class="find"></div>
    <table class="book">
      <thead><tr><th>No.</th><th>The claim</th><th>Decision</th></tr></thead>
      <tbody>${cases.map((c) => `<tr>
        <td class="no">${c.n}</td>
        <td><a href="#/case/${c.n}">${c.claim}</a><span class="note">${c.line}</span></td>
        <td>${tag(c.verdict)}</td></tr>`).join("")}</tbody>
    </table>
    <h2>Reading a decision</h2>
    <dl class="key">
      <dt>${tag("strong")}</dt><dd>It clears the statistical bar and the effect is big enough to matter.</dd>
      <dt>${tag("some")}</dt><dd>It clears the bar, but the effect is small or could be small.</dd>
      <dt>${tag("myth")}</dt><dd>There was enough data to rule out an effect big enough to matter.</dd>
      <dt>${tag("cant_tell")}</dt><dd>The range of plausible answers includes both "nothing" and "quite a lot".</dd>
      <dt>${tag("not_enough")}</dt><dd>Too few balls to say anything at all.</dd>
    </dl>
    <p>Want to check a player yourself? Open the <a href="#/explorer">explorer</a>. Want to know how a stat like
    this fools people? Start with <a href="#/fooled">not fooling yourself</a>.</p>
  </div>`);
  page.querySelector(".find")!.append(searchBox("home"));
  say(page, `<p>Of the ${cases.length} sayings checked in ${LABEL}: <b>${backed}</b> backed by the data, <b>${myths}</b> look like myths, <b>${open}</b> cannot be decided.</p>`);
  return page;
}
