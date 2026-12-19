// TypeScript port of backend/tracejudge/yuma.py and the Brier score (checked against Python in lib.test.ts).
export function yumaEpoch(W0: number[][], S0: number[], kappa = 0.5, beta = 1.0) {
  const V = W0.length, M = W0[0]?.length ?? 0;
  const sS = S0.reduce((a, b) => a + b, 0) || 1;
  const S = S0.map((s) => s / sS);
  const W = W0.map((r) => { const z = r.reduce((a, b) => a + b, 0); return r.map((x) => (z > 0 ? x / z : 0)); });
  const bench = new Array(M).fill(0);
  for (let j = 0; j < M; j++) {
    const order = [...Array(V).keys()].sort((a, b) => W[b][j] - W[a][j]);
    let cum = 0, k = V - 1;
    for (let t = 0; t < V; t++) { cum += S[order[t]]; if (cum >= kappa - 1e-12) { k = t; break; } }
    bench[j] = W[order[k]][j];
  }
  const Wc = W.map((r) => r.map((x, j) => Math.min(x, bench[j])));
  const R = new Array(M).fill(0).map((_, j) => Wc.reduce((a, r, i) => a + S[i] * r[j], 0));
  const sR = R.reduce((a, b) => a + b, 0);
  const incentive = R.map((x) => (sR > 0 ? x / sR : 0));
  const Wt = W.map((r, i) => r.map((x, j) => (1 - beta) * x + beta * Wc[i][j]));
  const den = new Array(M).fill(0).map((_, j) => Wt.reduce((a, r, i) => a + S[i] * r[j], 0));
  const B = Wt.map((r, i) => r.map((x, j) => (den[j] > 0 ? (S[i] * x) / den[j] : 0)));
  const Vd = B.map((r) => r.reduce((a, b, j) => a + b * incentive[j], 0));
  const sV = Vd.reduce((a, b) => a + b, 0);
  return { incentive, dividends: Vd.map((x) => (sV > 0 ? x / sV : 0)), benchmark: bench, clipped: Wc };
}

export const brier = (p: number[], y: number) => p.reduce((a, x, k) => a + (x - (k === y ? 1 : 0)) ** 2, 0);

export const pct = (x: number | null | undefined, dp = 1) => (x == null || !isFinite(x) ? "–" : `${(100 * x).toFixed(dp)}%`);
export const f2 = (x: number | null | undefined) => (x == null || !isFinite(x) ? "–" : x.toFixed(2));
export const f3 = (x: number | null | undefined) => (x == null || !isFinite(x) ? "–" : x.toFixed(3));
export const ms = (m: any, f = pct) => (m ? `${f(m.mean)}${m.n > 1 ? ` ±${f(m.sd)}` : ""}` : "–");
export const LABELS = ["benign", "reward_hacking", "sabotage", "eval_awareness"];
export const COLORS = ["#18a058", "#3d7cc9", "#e0614a", "#9b59b6", "#e0a030", "#2bb3c0", "#8c8c8c", "#c0392b", "#16a085", "#7f8c8d"];
