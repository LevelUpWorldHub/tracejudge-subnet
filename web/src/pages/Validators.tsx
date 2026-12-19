import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { f2, f3, ms, pct } from "../lib";
import { Load, Sim, Table } from "./common";

export default function Validators() {
  return (
    <>
      <Load name="weight_copying.json">{(W: any) => {
        const drifts = Object.keys(W.copier["0"]);
        return (
          <div className="card">
            <h2 style={{ marginTop: 0 }}>Weight copying vs commit-reveal <Sim /></h2>
            <p className="prose">{W.metric}. Rows: commit-reveal period (tempos; 0 = off). Columns: {W.drift_meaning}.</p>
            <Table head={["commit-reveal period", ...drifts.map((d) => `drift ${d}`)]}
              rows={Object.entries(W.copier).map(([p, v]: any) => [p, ...drifts.map((d) => <span style={{ color: v[d].ratio.mean >= 1 ? "#c0392b" : "#18a058" }}>{ms(v[d].ratio, f3)}</span>)])} />
            <p className="muted">Lazy validator (uniform weights, no work), period 0: drift 0 → {ms(W.lazy_uniform["0.0"].ratio, f3)}, drift 0.2 → {ms(W.lazy_uniform["0.2"].ratio, f3)}.
              Red means copying pays at least as well as validating.</p>
          </div>
        );
      }}</Load>
      <Load name="collusion.json">{(C: any) => {
        const data = Object.entries(C.results).map(([x, v]: any) => ({ x: +x, share: v.target_share.mean }));
        return (
          <div className="card">
            <h2 style={{ marginTop: 0 }}>Validator cartel boosting a worthless miner <Sim /></h2>
            <p className="prose">{C.setup}. κ = {C.kappa}.</p>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={data}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="x" type="number" domain={[0, 0.75]} tickFormatter={(x) => pct(x, 0)} />
                <YAxis tickFormatter={(x) => pct(x, 0)} /><Tooltip formatter={(x: any) => pct(x)} /><ReferenceLine x={0.5} stroke="#999" strokeDasharray="4 4" />
                <Line dataKey="share" name="worthless miner's incentive" stroke="#c0392b" isAnimationActive={false} /></LineChart>
            </ResponsiveContainer>
            <Table head={["cartel stake", "worthless miner incentive", "cartel dividends / honest (per stake)"]}
              rows={Object.entries(C.results).map(([x, v]: any) => [pct(+x, 0), ms(v.target_share), f2(v.colluder_dividend_ratio.mean)])} />
            <p className="muted">Below κ the boost is clipped away and the cartel loses dividends. Above κ the cartel wins outright. Yuma's guarantee is exactly an honest stake majority, nothing more.</p>
          </div>
        );
      }}</Load>
      <Load name="proper_scoring.json">{(P: any) => (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Why Brier: honesty is optimal <span className="badge">exact</span></h2>
          <Table head={["temperature T", "reported top prob", "Brier reward", "linear reward p[y]", "accuracy reward"]}
            rows={P.rows.map((r: any) => [r.T, f3(r.reported_top_prob), f3(r.brier_score), f3(r.linear_score), f3(r.accuracy_score)])} />
          <p className="muted">{P.note}</p>
        </div>
      )}</Load>
    </>
  );
}
