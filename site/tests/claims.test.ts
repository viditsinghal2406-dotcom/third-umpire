import { describe, expect, it } from "vitest";
import meta from "../public/data/meta.json";
import data from "../public/data/player_claims.json";
import { boundary, chase, combine, death, dots, findPlayer, matchup, nineties, searchList, type PlayerClaims, type Test } from "../src/claims";

const d = data as unknown as PlayerClaims;
const t = (v: Test["v"], opp = false, est = 0): Test => ({ v, opp, est, lo: est - 0.1, hi: est + 0.1, balls: 500, econ: 8, overs: 40 });
// busiest players first, as on the site
const list = searchList(d, new Map(meta.players.map((p: any) => [p.id, (p.bat ?? 0) + (p.bowl ?? 0)])));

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
    expect(up.why).toContain("claim holds");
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
      const readings = [matchup(name, c["1"], d.min, "LA orthodox"), matchup(name, c["1"], d.min, "Legbreak"), nineties(name, c["2"], d.min),
        boundary(name, c["3"], d.min), dots(name, c["4"]), death(name, c["5"], d.min), chase(name, c["6"], d.min)];
      for (const r of readings) {
        const words = [r.why, ...r.measures.map((m) => `${m.text} ${m.chart ? m.chart.fmt(m.chart.est) : ""}`)].join(" ");
        expect(words, `${name}: ${words}`).not.toMatch(bad);
      }
    }
  });
});

describe("bowling types", () => {
  it("says which measure the support comes from", () => {
    const c = { balls: 900, D: 40, styles: { Offbreak: { balls: 200, d: 3, exp: 8, out: t("myth", false, -0.5), sr: t("some", false, 0.2) } } };
    expect(matchup("A", c, d.min, "Offbreak").why).toContain("slower scoring, not on getting out");
  });
});

describe("search", () => {
  it("finds players by full name, short name or surname", () => {
    for (const q of ["Virat Kohli", "V Kohli", "virat", "kohli virat"]) expect(findPlayer(list, q)?.short).toBe("V Kohli");
    expect(findPlayer(list, "Jasprit")?.short).toBe("JJ Bumrah");
    expect(findPlayer(list, "")).toBeUndefined();
    expect(findPlayer(list, "zzzz")).toBeUndefined();
  });
});
