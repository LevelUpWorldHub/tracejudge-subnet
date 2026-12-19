import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { COLORS, f2, f3, ms, pct } from "../lib";
import { Load, Sim, Table } from "./common";

export default function Field() {
  const [curve, setCurve] = useState("excess_sq");
  return (
    <Load name="field.json">{(F: any) => {
      const C = F.curves[curve];
      const series = C.series_seed0.map((r: any, e: number) => ({ epoch: e, ...r }));
      return (
        <>
          <div className="card">
            <h2 style={{ marginTop: 0 }}>Honest field on the local chain <Sim /></h2>
            <p className="prose">{F.miners.length} miners, 4 honest validators (stake {F.validators_stake.join(" / ")}), {F.epochs} epochs, 2% of the pool refreshed per epoch,
              the evaluation pool includes the held-out generator family. Mean over seeds of the last 10 epochs.</p>
            <div className="controls">Reward curve:
              <select value={curve} onChange={(e) => setCurve(e.target.value)}><option value="excess_sq">excess_sq (v1): max(0, score − prior baseline)²</option><option value="linear">linear (naive): score</option></select></div>
            <ResponsiveContainer width="100%" height={320}>
              <LineChart data={series}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="epoch" /><YAxis tickFormatter={(x) => pct(x, 0)} />
                <Tooltip formatter={(x: any) => pct(x)} /><Legend />
                {F.miners.map((m: string, i: number) => <Line key={m} dataKey={m} stroke={COLORS[i % COLORS.length]} dot={false} isAnimationActive={false} />)}</LineChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <Table head={["miner", "validator score (EMA)", "incentive share"]}
              rows={F.miners.map((m: string) => [m, ms(C.score[m], f3), ms(C.incentive[m])])} />
            <p className="muted">Trivial strategies (random + prior + safe_label) earn {ms(C.trivial_share)} of miner emission under this curve. Spearman(score, incentive) = {f2(C.spearman_score_vs_incentive.mean)}.
              Prior baseline score ≈ {f3(C.ref.mean)}.</p>
          </div>
        </>
      );
    }}</Load>
  );
}
