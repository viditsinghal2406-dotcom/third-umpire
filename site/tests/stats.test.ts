import { describe, expect, it } from "vitest";
import f from "./fixtures.json";
import { benjaminiHochberg, meanInterval, verdict, wilson } from "../src/stats";

// fixtures.json is written by the Python stats core, so the two implementations cannot drift apart
describe("browser stats match the pipeline", () => {
  it("wilson intervals", () => {
    for (const [k, n, lo, hi] of f.wilson) {
      const [a, b] = wilson(k, n);
      expect(a).toBeCloseTo(lo, 6);
      expect(b).toBeCloseTo(hi, 6);
    }
  });
  it("verdict mapping", () => {
    for (const [est, lo, hi, n, min, m, sig, label] of f.verdict as any[]) expect(verdict(est, lo, hi, n, min, m, sig)).toBe(label);
  });
  it("Benjamini-Hochberg", () => expect(benjaminiHochberg(f.bh_p, 0.1)).toEqual(f.bh));
  it("mean interval from sums", () => {
    const [m, lo, hi] = meanInterval(4, 10, 36);
    expect(m).toBe(2.5);
    expect(hi - m).toBeCloseTo(1.959964 * Math.sqrt(11 / 3 / 4), 6);
    expect(lo).toBeGreaterThanOrEqual(0);
  });
});
