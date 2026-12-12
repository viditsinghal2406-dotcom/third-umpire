// The "In plain words" column: what each page is doing, without the statistics vocabulary.
import type { Meta } from "./data";
import type { Label } from "./stats";

const MEANS: Record<Label, string> = {
  strong: "Yes. The data clearly back this, and the difference is big enough to matter.",
  some: "Partly. The data back it, but the difference may be small.",
  myth: "No. If it happens at all, it is too small to matter.",
  cant_tell: "Not clear. The numbers fit “nothing there” and also “quite a lot there”.",
  not_enough: "Nobody can say yet. There are too few balls.",
};
/** `opposite`: the data do not merely rule the claim out, they lean clearly the other way. */
export const verdictMeans = (v: Label, opposite = false) => (v === "myth" && opposite ? "No. If anything, the reverse happens." : MEANS[v]);

/** The one-line answer for a case file, worded for what that claim's verdict stands for. */
export function caseMeaning(n: number, d: any, v: Label): string {
  if (v === "some" && (n === 6 || n === 8)) return "Yes, but only for a few.";
  if (v === "some" && n === 7) return "Partly. Scores did jump, but it is hard to pin that on the rule.";
  const c = n === 2 ? d.comparisons["90s vs 70-89"] : undefined;
  const opposite = n === 2 ? c.runs.lo > 0 || c.hazard.hi < 0 : n === 3 ? d.excess_hi < 0 : n === 4 ? d.bins[3].hi < 1 : false;
  return verdictMeans(v, opposite);
}

export const COVERAGE = "The international matches are not complete: there is nothing from before the early 2000s, Afghanistan\u2019s matches are left out by the data source, and ODIs and T20 internationals count only matches between today\u2019s full member nations that were not cut short by rain.";

/** Sets what the column says about what is on screen right now. Pages call this whenever it changes. */
export function say(root: HTMLElement, html: string) {
  root.dataset.now = html;
  root.dispatchEvent(new Event("plain", { bubbles: true }));
}

export const count = (n: number, one: string, many: string) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

interface Guide { what: string; how: string; words: [string, string][] }

const WORDS = {
  strike: ["Strike rate", "Runs scored for every 100 balls. Higher means quicker scoring."],
  economy: ["Economy", "Runs a bowler gives away per over of six balls. Lower is better."],
  dot: ["Dot ball", "A ball with no run at all."],
  boundary: ["Boundary", "A four or a six."],
  dismissal: ["Dismissal", "A batter getting out."],
  range: ["The line with whiskers", "Where the true figure probably lies. A long line means we are unsure."],
  expected: ["Expected", "What an ordinary player would have done on the very same kind of balls."],
} satisfies Record<string, [string, string]>;

function caseGuide(n: number, meta: Meta): Guide {
  const deathOvers = meta.format === "odi" ? "41 to 50" : "16 to 20";
  const all: Guide[] = [
    {
      what: "Is there one kind of bowling a batter is unusually bad against?",
      how: "For every batter, count how often each kind of bowling gets him out, and compare that with an ordinary batter facing the same sort of balls. Scoring speed is checked too.",
      words: [["Kinds of bowling", "Fast (pace) or slow (spin), from the right or left arm."], WORDS.expected, WORDS.range],
    },
    {
      what: "Do batters get nervous when they are close to 100?",
      how: "Compare how batters score and get out on 90 to 99 with how they do on 70 to 89.",
      words: [["The nineties", "The scores from 90 to 99."], WORDS.strike, WORDS.dismissal],
    },
    {
      what: "After a four or a six, is the next ball more likely to be one as well?",
      how: "Shuffle the order of each batter's balls many times. If real cricket has more back-to-back boundaries than the shuffled versions, something is going on.",
      words: [WORDS.boundary, ["Shuffling", "Putting the same balls in a random order, to see what luck alone does."]],
    },
    {
      what: "After several balls with no run, is a wicket more likely?",
      how: "Compare the next ball after a run of dots with balls in the same kind of situation that had no such run.",
      words: [WORDS.dot, ["Odds", "A way of saying how likely. 1.00× means no change, 1.20× means a bit more likely."]],
    },
    {
      what: "Are some bowlers really better than others at the end of an innings?",
      how: `For overs ${deathOvers}, work out what each ball usually costs at that ground in that season, then see who gives away less.`,
      words: [["Death overs", `The last overs, ${deathOvers}, when batters swing hard.`], WORDS.economy, WORDS.expected],
    },
    {
      what: "When a chase gets harder, do some batters slow down more than others?",
      how: "For each batter, compare scoring when the chase is on course with scoring when it is slipping. Then compare that change with everyone else's.",
      words: [["Chase", "The second innings, batting to beat a target."], ["Required rate", "Runs needed per over to win."], WORDS.strike],
    },
    {
      what: "Did scores jump because teams were allowed an extra substitute player?",
      how: "Scores were already rising. So draw where they were heading before the rule, and see how far above that line they landed.",
      words: [["Impact Player", "A rule that lets each side swap in one extra player during a match."], ["Trend", "The direction scores were already moving in."]],
    },
    {
      what: "At some grounds, is it really better to bat second?",
      how: "For each ground, count how often the side batting second wins, and compare it with other grounds in the same seasons.",
      words: [["Chase", "Batting second, to beat a target."], ["Toss", "The coin flip that decides who chooses to bat or bowl."]],
    },
  ];
  return all[n - 1];
}

function guide(page: string, arg: string | undefined, meta: Meta): Guide {
  if (page === "case") {
    const n = Math.min(8, Math.max(1, Number(arg) || 1));
    return meta.cases.includes(n) ? caseGuide(n, meta)
      : { what: "This question does not fit this format.", how: "Pick another format in the row at the top, or go back to the case book.", words: [] };
  }
  if (page === "explorer") return {
    what: "Look up one player in one exact situation.",
    how: "Choose a player, then narrow it down: which overs, what kind of bowling, how many wickets have fallen. The page compares the player with everyone else in that same situation.",
    words: [WORDS.strike, WORDS.economy, WORDS.range, ["Wickets down", "How many batters are already out."]],
  };
  if (page === "h2h") return {
    what: "What happens when one batter meets one bowler.",
    how: "Pick the two players. A few balls between them can look dramatic by luck, so the page also works out what you would expect from how each does against everybody.",
    words: [["Raw record", "Exactly what happened between the two."], ["Shrunk estimate", "The raw record pulled toward what is expected, more strongly when there are few balls."], WORDS.range],
  };
  if (page === "fooled") return {
    what: "Four ways cricket numbers can trick you.",
    how: "Each part has a button or a slider. Press it and watch how luck alone can create a pattern. This page always uses IPL matches.",
    words: [["Luck", "What would happen even if no player were any better than another."], WORDS.strike],
  };
  if (page === "player") return {
    what: "One player, asked the same questions in every format where this data has matches of his.",
    how: "Each column of the table is a format and each row is a saying about him. Tap a result to see the numbers behind it. “Too few” is common, because one player's record is small.",
    words: [["Format", "IPL, T20 internationals, one-day internationals or Test matches."], WORDS.expected, WORDS.range],
  };
  return {
    what: "Things people often say about cricket, each checked against every ball bowled in these matches.",
    how: "Tap a saying to see how it was checked, or search a player to ask about one person. The row at the top switches format.",
    words: [["Format", "IPL, T20 internationals, one-day internationals or Test matches."], ["Decision", "The answer for each saying: strong, some, myth, can't tell, or not enough balls."]],
  };
}

export function guideHtml(page: string, arg: string | undefined, meta: Meta): string {
  const g = guide(page, arg, meta);
  return `<h3>What this page is</h3><p>${g.what}</p><h3>How it works</h3><p>${g.how}</p>
    <div class="now"></div>${g.words.length ? `<h3>Words used here</h3><dl>${g.words.map(([w, m]) => `<dt>${w}</dt><dd>${m}</dd>`).join("")}</dl>` : ""}`;
}

/** The finding of a case file in one or two everyday sentences, from the same numbers the page draws. */
export function caseAnswer(n: number, d: any): string {
  const pctOf = (logRatio: number) => Math.round(100 * Math.abs(Math.expm1(logRatio)));
  if (n === 1) {
    const found = (d.summary.strong ?? 0) + (d.summary.some ?? 0);
    const scoring = (d.summary_scoring.strong ?? 0) + (d.summary_scoring.some ?? 0);
    return `We found ${found ? count(found, "clear weakness", "clear weaknesses") : "no clear weakness"} against one kind of bowling, judged by how often the batter gets out. On scoring speed, ${count(scoring, "batter-and-bowling match-up stands", "batter-and-bowling match-ups stand")} out.`;
  }
  if (n === 2) {
    const c = d.comparisons["90s vs 70-89"];
    const runs = `In the nineties batters score about ${pctOf(c.runs.log_ratio)}% ${c.runs.log_ratio < 0 ? "slower" : "faster"} than before.`;
    return c.hazard.lo > 0 || c.hazard.hi < 0
      ? `${runs} They get out about ${pctOf(c.hazard.log_ratio)}% ${c.hazard.log_ratio < 0 ? "less" : "more"} often.`
      : `${runs} We cannot see a clear change in how often they get out.`;
  }
  if (n === 3) {
    const extra = 100 * d.excess;
    return `In every 100 balls that follow a boundary, about ${Math.abs(extra).toFixed(1)} ${extra < 0 ? "fewer" : "more"} go for four or six than luck alone would give.`;
  }
  if (n === 4) {
    const t = d.bins[3], long = d.top.replace("+", "");
    const change = `After ${long} or more dot balls, a wicket is about ${Math.round(100 * Math.abs(t.or - 1))}% ${t.or < 1 ? "less" : "more"} likely`;
    return t.lo < 1 && t.hi > 1 ? `${change}, but it could easily be no change at all.` : `${change}.`;
  }
  if (n === 5) {
    const best = d.bowlers.filter((b: any) => b.verdict === "strong").map((b: any) => b.full);
    const some = d.bowlers.filter((b: any) => b.verdict === "some").length;
    return best.length ? `Clearly better than the rest at the end: ${best.join(", ")}.`
      : some ? `${count(some, "bowler gives", "bowlers give")} away fewer runs than expected, though not by much for certain.` : "No bowler is clearly better than the rest.";
  }
  if (n === 6) {
    const out = d.batters.filter((b: any) => b.verdict === "some" || b.verdict === "strong");
    const slower = out.filter((b: any) => b.y < 0).length, quicker = out.length - slower;
    return `${slower ? count(slower, "batter clearly slows", "batters clearly slow") : "No batter clearly slows"} down more than others. ${quicker ? `${count(quicker, "batter clearly speeds", "batters clearly speed")} up more.` : ""}`;
  }
  if (n === 7) return `First-innings scores are about ${d.baselines.first.linear.excess.toFixed(0)} runs higher than the old trend pointed to. That does not prove the rule caused it.`;
  return d.passed_bh ? `${count(d.passed_bh, "ground leans", "grounds lean")} one way by more than luck would explain.` : "No ground leans one way by more than luck could manage.";
}
