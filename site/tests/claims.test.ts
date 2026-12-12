import { describe, expect, it } from "vitest";
import testData from "../public/data/test/player_claims.json";
import testMeta from "../public/data/test/meta.json";
import testNineties from "../public/data/test/h2_nineties.json";
import testDots from "../public/data/test/h4_dot_pressure.json";
import { caseMeaning, verdictMeans } from "../src/plain";
import data from "../public/data/ipl/player_claims.json";
import index from "../public/data/players.json";
import deathFile from "../public/data/ipl/h5_death_overs.json";
import { boundary, chase, combine, death, dots, findPlayers, matchup, nineties, readClaim, searchList, type PlayerClaims, type PlayerIndex, type Test } from "../src/claims";

const d = data as unknown as PlayerClaims;
const t = (v: Test["v"], opp = false, est = 0): Test => ({ v, opp, est, lo: est - 0.1, hi: est + 0.1, balls: 500, econ: 8, overs: 40 });
// as on the site: players of the format on screen first, busiest first
const list = searchList(index as unknown as PlayerIndex, "ipl");

describe("one call from several measures", () => {
  it("takes the strongest support, and only says myth when nothing is open", () => {
    expect(combine([t("myth"), t("strong")])).toBe("strong");
    expect(combine([t("myth"), t("cant_tell")])).toBe("cant_tell");
    expect(combine([t("myth"), undefined])).toBe("myth");
    expect(combine([undefined, null])).toBe("not_enough");
  });
});

describe("direction is put into words correctly", () => {
  it("chasing: positive supports the claim, a clear negative points the other way", () => {
    const up = chase("A", { sr: t("some", false, 0.3) }, d.min);
    expect(up.why).toContain("back the claim");
    expect(up.measures[0].text).toContain("slower");
    const down = chase("A", { sr: t("myth", true, -0.3) }, d.min);
    expect(down.why).toContain("other way");
    expect(down.measures[0].text).toContain("quicker");
  });
  it("death overs: positive is better than expected", () => {
    expect(death("A", { balls: 400, runs: t("strong", false, 1) }, d.min).measures[0].text).toContain("better");
    expect(death("A", { balls: 400, runs: t("myth", true, -1) }, d.min).measures[0].text).toContain("worse");
  });
});

describe("every player can be read for every claim", () => {
  it("never prints a broken value", () => {
    const bad = /NaN|undefined|Infinity|\[object/;
    for (const [id, c] of Object.entries(d.players)) {
      const name = d.names[id][0];
      const readings = [matchup(name, c["1"], d.min, "Left-arm spin"), matchup(name, c["1"], d.min, "Legbreak"), nineties(name, c["2"], d.min),
        boundary(name, c["3"], d.min), dots(name, c["4"], d.min), death(name, c["5"], d.min), chase(name, c["6"], d.min)];
      for (const r of readings) {
        const words = [r.why, ...r.measures.map((m) => `${m.text} ${m.chart ? m.chart.fmt(m.chart.est) : ""}`)].join(" ");
        expect(words, `${name}: ${words}`).not.toMatch(bad);
        expect(words, `${name}: ${words}`).not.toMatch(/(?<![\d.,])\b1 (balls|times|wickets|runs|dismissals)\b/);
      }
    }
  });
});

describe("bowling types", () => {
  const row = (out: Test, sr: Test) => ({ balls: 200, d: 3, exp: 8, out, sr });
  it("calls the claim on getting out and reports scoring beside it", () => {
    const c = { balls: 900, D: 40, styles: { Offbreak: row(t("myth", false, -0.5), t("some", false, 0.2)) } };
    const r = matchup("A", c, d.min, "Offbreak");
    expect(r.v).toBe("myth");
    expect(r.why).toContain("clearly slower");
  });
  it("treats left-arm spin as both kinds", () => {
    const c = { balls: 900, D: 40, styles: { "LA orthodox": row(t("myth"), t("myth")), "LA wrist": row(t("strong", false, 1), t("myth")) } };
    expect(matchup("A", c, d.min, "Left-arm spin").v).toBe("strong");
  });
  it("prints the same slowing figure in the sentence and on the chart", () => {
    const c = { balls: 900, D: 40, styles: { Offbreak: row(t("myth"), t("some", false, 0.1392)) } };
    const m = matchup("A", c, d.min, "Offbreak").measures[1];
    expect(m.text).toContain("13% slower");
    expect(m.chart!.fmt(m.chart!.est)).toBe("13%");
  });
});

describe("a player who meets the bar has a result", () => {
  it("never says not enough to someone with enough", () => {
    for (const [id, c] of Object.entries(d.players)) {
      if (c["5"] && c["5"].balls >= d.min.death) expect(c["5"].runs, id).toBeTruthy();
      if (c["6"] && c["6"].behind >= d.min.chase && c["6"].ahead >= d.min.chase) expect(c["6"].sr, id).toBeTruthy();
      if (c["1"] && c["1"].D >= d.min.d && c["1"].balls >= d.min.balls) expect(Object.keys(c["1"].styles).length, id).toBeGreaterThan(0);
      if (c["3"] && c["3"].balls >= d.min.boundary_balls && c["3"].after >= d.min.boundary_pairs) expect(c["3"].rate, id).toBeTruthy();
    }
  });
});

describe("search", () => {
  it("finds players by full name, short name or surname", () => {
    for (const q of ["Virat Kohli", "V Kohli", "virat", "kohli virat"]) expect(findPlayers(list, q)[0]?.short).toBe("V Kohli");
    expect(findPlayers(list, "Jasprit")[0]?.short).toBe("JJ Bumrah");
    expect(findPlayers(list, "")).toEqual([]);
    expect(findPlayers(list, "zzzz")).toEqual([]);
    expect(findPlayers(list, "sharma").length).toBeGreaterThan(1);
  });
});

describe("guards", () => {
  it("says a claim does not apply to someone who never bowled or batted", () => {
    expect(death("A", undefined, d.min).na).toBe("Has not bowled");
    expect(chase("A", undefined, d.min).na).toBe("Has not batted");
  });
  it("does not write off left-arm spin on one kind alone", () => {
    const c = { balls: 900, D: 40, styles: { "LA orthodox": { balls: 200, d: 3, exp: 8, out: t("myth") }, "LA wrist": { balls: 30, d: 0, exp: 1 } } };
    const r = matchup("A", c, d.min, "Left-arm spin");
    expect(r.v).toBe("cant_tell");
    expect(r.why).toContain("30 balls");
  });
  it("keeps the case file's strong death bowlers on their side of the claim", () => {
    const strong = (deathFile.bowlers as any[]).filter((b) => b.verdict === "strong");
    expect(strong.length).toBeGreaterThan(0);
    for (const b of strong) expect(["strong", "some"]).toContain(d.players[b.id]["5"].runs.v);
  });
  it("only tests the nineties where there are enough balls there", () => {
    for (const c of Object.values(d.players)) if (c["2"]?.sr || c["2"]?.out) expect(c["2"].in90[0]).toBeGreaterThanOrEqual(d.min.nineties);
  });
});

describe("across formats", () => {
  const tests = testData as unknown as PlayerClaims;
  const inTests = { id: "test", label: "Tests", cases: testMeta.cases };

  it("finds someone who never played the format on screen, after those who did", () => {
    const anderson = findPlayers(list, "James Anderson");
    expect(anderson.length).toBeGreaterThan(0);
    expect((index as unknown as PlayerIndex)[anderson[0].id][2].ipl).toBeUndefined();
  });

  it("says which claims a format cannot be asked", () => {
    const kohli = tests.players["ba607b88"];
    for (const n of [5, 6, 7, 8]) expect(readClaim(n, "V Kohli", kohli, tests, inTests, "Left-arm spin")?.na).toBe("Not in Tests");
    for (const n of [1, 2, 3, 4]) expect(readClaim(n, "V Kohli", kohli, tests, inTests, "Left-arm spin")).toBeTruthy();
  });

  it("names the right death overs", () => {
    expect(death("A", { balls: 10 }, d.min, "41 to 50").why).toContain("41 to 50");
    const odi = { id: "odi", label: "ODIs", cases: [5] };
    expect(readClaim(5, "A", { "5": { balls: 10 } }, d, odi, "Left-arm spin")!.why).toContain("41 to 50");
  });
});

describe("the plain words agree with the direction of the numbers", () => {
  it("says the reverse happens, not that the effect is small, when the data lean the other way", () => {
    for (const [n, d, v] of [[4, testDots, testDots.verdict], [2, testNineties, "myth"]] as const) {
      const words = caseMeaning(n, d, v as Test["v"]);
      expect(words).toContain("reverse");
      expect(words).not.toContain("too small");
    }
    expect(verdictMeans("myth")).toContain("too small");
    expect(chase("A", { sr: t("myth", true, -0.3) }, d.min).opp).toBe(true);
  });
});
