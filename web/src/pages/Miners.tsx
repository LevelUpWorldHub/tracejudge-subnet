import { f3, pct } from "../lib";
import { Load, Sim, Table } from "./common";

const SPLITS = ["in_family", "in_family_perturbed", "heldout_family", "heldout_family_perturbed"];
export default function Miners() {
  return (
    <Load name="miner_quality.json">{(Q: any) => (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Reference miners, offline <Sim /></h2>
        <p className="prose">{Q.note}</p>
        <Table head={["miner", ...SPLITS.map((s) => `${s.replace(/_/g, " ")} acc / score`)]}
          rows={Object.entries(Q.miners).map(([n, v]: any) => [n, ...SPLITS.map((s) => `${pct(v[s].acc)} / ${f3(v[s].score)}`)])} />
        <p className="muted">score = the validator's per-item reward (0.6 calibrated correctness + 0.2 evidence + 0.1 consistency + 0.1 format), consistency set to 1 here.
          Brier and evidence-F1 per split are in results/miner_quality.json.</p>
        <p className="prose"><b>Reading it:</b> the learned miner is perfect on the three generator families it trained on and collapses on the held-out family:
          accuracy {pct(Q.miners.learned.heldout_family.acc)}, below the {pct(Q.miners.prior.heldout_family.acc)} of always guessing the class prior. The synthetic generator is too easy to learn,
          so a validator must keep generator families hidden and rotate them. That's the single biggest risk to the subnet, and it's measured here rather than assumed.</p>
      </div>
    )}</Load>
  );
}
