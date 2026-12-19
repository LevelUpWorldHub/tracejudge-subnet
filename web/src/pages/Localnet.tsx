import { useState } from "react";
import { f3, pct } from "../lib";
import { Load, Sim, Table } from "./common";

export default function Localnet() {
  const [i, setI] = useState(-1);
  return (
    <Load name="localnet_trace.json">{(L: any) => {
      const k = i < 0 ? L.snapshots.length - 1 : i;
      const s = L.snapshots[k];
      return (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Local chain metagraph <Sim /></h2>
          <p className="prose">An end-to-end run on the in-memory chain: 3 honest validators, 1 weight copier, commit-reveal period {L.commit_reveal_period}. This is the same loop
            <code> make localnet</code> prints, and the shape the testnet metagraph will have.</p>
          <div className="controls">epoch <input type="range" min={0} max={L.snapshots.length - 1} value={k} onChange={(e) => setI(+e.target.value)} /> {s.epoch}</div>
          <Table head={["uid", "role", "tag", "stake", "incentive", "dividends"]}
            rows={s.neurons.map((n: any) => [n.uid, n.role, n.tag, n.role === "validator" ? pct(n.stake, 0) : "–", n.role === "miner" ? pct(n.incentive) : "–", n.role === "validator" ? pct(n.dividends) : "–"])} />
          <h4>Validator 0's last round</h4>
          <Table head={["miner", "accuracy", "raw score"]} rows={Object.keys(L.last_round.raw).map((t) => [t, pct(L.last_round.acc[t]), f3(L.last_round.raw[t])])} />
          <p className="muted">prior-baseline score {f3(L.last_round.ref)}; miners scoring at or below it get zero weight.</p>
        </div>
      );
    }}</Load>
  );
}
