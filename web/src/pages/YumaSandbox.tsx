import { useMemo, useState } from "react";
import { f3, pct, yumaEpoch } from "../lib";
import { Sim, Table } from "./common";

export default function YumaSandbox() {
  const [cartel, setCartel] = useState(0.3);
  const [boost, setBoost] = useState(0.5);
  const [kappa, setKappa] = useState(0.5);
  const honestW = [0.45, 0.3, 0.15, 0.1, 0.0];
  const r = useMemo(() => {
    const S = [(1 - cartel) / 2, (1 - cartel) / 2, cartel];
    const cw = honestW.map((x, j) => (1 - boost) * x + (j === 4 ? boost : 0));
    return { S, ...yumaEpoch([honestW, honestW, cw], S, kappa) };
  }, [cartel, boost, kappa]);
  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>Yuma Consensus sandbox <Sim /></h2>
      <p className="prose">Runs in your browser: a TypeScript port of <code>backend/tracejudge/yuma.py</code>, checked against Python in the test suite. Two honest validators
        weight miners A–D by quality. A cartel validator moves part of its weight to miner E, which is worthless.</p>
      <div className="controls">
        <label>cartel stake {pct(cartel, 0)} <input type="range" min={0} max={0.9} step={0.01} value={cartel} onChange={(e) => setCartel(+e.target.value)} /></label>
        <label>boost {pct(boost, 0)} <input type="range" min={0} max={1} step={0.05} value={boost} onChange={(e) => setBoost(+e.target.value)} /></label>
        <label>κ {kappa.toFixed(2)} <input type="range" min={0.05} max={1} step={0.05} value={kappa} onChange={(e) => setKappa(+e.target.value)} /></label>
      </div>
      <Table head={["miner", "honest weight", "consensus benchmark", "incentive"]}
        rows={["A", "B", "C", "D", "E (worthless)"].map((m, j) => [m, f3(honestW[j]), f3(r.benchmark[j]), pct(r.incentive[j])])} />
      <Table head={["validator", "stake", "dividends", "dividends / stake"]}
        rows={["honest 1", "honest 2", "cartel"].map((v, i) => [v, pct(r.S[i]), pct(r.dividends[i]), r.S[i] > 0 ? f3(r.dividends[i] / r.S[i]) : "–"])} />
      <p className="muted">Single epoch with no bond history, so bonds equal instant bonds. Formulas come from guides.learnbittensor.org/learn/yuma-consensus. Not modelled: liquid alpha, Yuma3, u16 quantisation.</p>
    </div>
  );
}
