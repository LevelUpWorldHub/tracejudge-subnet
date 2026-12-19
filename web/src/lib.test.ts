import { describe, expect, it } from "vitest";
import fx from "../public/data/yuma_fixture.json";
import { brier, yumaEpoch } from "./lib";

describe("yuma port matches python", () => {
  for (const c of (fx as any).cases) {
    it(c.name, () => {
      const r = yumaEpoch(c.W, c.S, c.kappa);
      r.incentive.forEach((x: number, j: number) => expect(x).toBeCloseTo(c.incentive[j], 9));
      r.dividends.forEach((x: number, i: number) => expect(x).toBeCloseTo(c.dividends[i], 9));
    });
  }
  it("brier", () => {
    expect(brier([1, 0, 0, 0], 0)).toBe(0);
    expect(brier([0, 1, 0, 0], 0)).toBe(2);
  });
});
