import type { Meta } from "../data";
import { commas, el, tag } from "../ui";
import { summaries } from "./cases";

export async function home(meta: Meta): Promise<HTMLElement> {
  const cases = await summaries();
  return el(`<div class="home">
    <h1>Eight things people say about cricket</h1>
    <p class="lede">I kept hearing these on commentary and from friends, stated as fact. So I went through
    ${commas(meta.balls)} IPL deliveries and asked each one to prove it. Some survive. Several just cannot be
    settled with the balls we have, and I would rather tell you that than guess.</p>
    <table class="book">
      <thead><tr><th>No.</th><th>The claim</th><th>Decision</th></tr></thead>
      <tbody>${cases.map((c, i) => `<tr>
        <td class="no">${i + 1}</td>
        <td><a href="#/case/${i + 1}">${c.claim}</a><span class="note">${c.line}</span></td>
        <td>${tag(c.verdict)}</td></tr>`).join("")}</tbody>
    </table>
    <h2>Reading a decision</h2>
    <dl class="key">
      <dt>${tag("strong")}</dt><dd>It clears the statistical bar and the effect is big enough to matter.</dd>
      <dt>${tag("some")}</dt><dd>It clears the bar, but the effect is small or could be small.</dd>
      <dt>${tag("myth")}</dt><dd>There was enough data to see a worthwhile effect, and there isn't one.</dd>
      <dt>${tag("cant_tell")}</dt><dd>The range of plausible answers includes both "nothing" and "quite a lot".</dd>
      <dt>${tag("not_enough")}</dt><dd>Too few balls to say anything at all.</dd>
    </dl>
    <p>Want to check a player yourself? Open the <a href="#/explorer">explorer</a>. Want to know how a stat like
    this fools people? Start with <a href="#/fooled">not fooling yourself</a>.</p>
  </div>`);
}
