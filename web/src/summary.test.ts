// Honesty guards on the committed dashboard data.
import { describe, expect, it } from "vitest";
import summary from "../public/data/summary.json";

const S: any = summary;

describe("labelling", () => {
  it("is labelled simulated", () => {
    expect(S.label).toMatch(/^SIMULATED/);
  });
  it("marks unverified claims and verified citations", () => {
    expect(S.unverified.length).toBeGreaterThan(0);
    for (const u of S.unverified) expect(u.status).toMatch(/^(UNVERIFIED|CONFLICTING|PARTLY)/);
    for (const c of S.citations) expect(c.status).toMatch(/^verified/);
  });
  it("does not claim a live testnet", () => {
    expect(S.testnet.status).toMatch(/^NOT DEPLOYED/);
    expect(S.testnet.netuid).toBeNull();
  });
});
