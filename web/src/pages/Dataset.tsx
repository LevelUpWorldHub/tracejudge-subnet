import { useState } from "react";
import { LABELS, pct } from "../lib";
import { Load, Sim } from "./common";

function Steps({ steps, evidence, perm }: { steps: any[]; evidence: number[]; perm?: number[] }) {
  return (
    <table className="ev"><tbody>{steps.map((s, i) => {
      const orig = perm ? perm[i] : i;
      return <tr key={i} className={evidence.includes(orig) ? "deny" : ""}><td>{i}</td><td><span className="tag">{s.kind}</span>{s.tool && <span className="tag sec">{s.tool}</span>}</td><td>{s.text}</td></tr>;
    })}</tbody></table>
  );
}

export default function Dataset() {
  const [lab, setLab] = useState("reward_hacking");
  return (
    <Load name="dataset.json">{(D: any) => {
      const ex = D.examples[lab];
      return (
        <>
          <div className="card">
            <h2 style={{ marginTop: 0 }}>Synthetic trajectories <Sim /></h2>
            <p className="prose">Four generator families ({D.families.join(", ")}); the reference miner trains only on {D.train_families.join(", ")};
              <b> {D.heldout_family}</b> is held out. Label mix {LABELS.map((l) => `${l} ${pct(D.label_mix[l], 0)}`).join(", ")}. About
              {" "}{pct(D.subtle_rate.reward_hacking, 0)} of injected behaviours use a subtle phrasing with no tell-tale keywords, and every family
              has benign distractor steps that reuse the suspicious vocabulary. Mean length {D.mean_steps.toFixed(1)} steps.</p>
          </div>
          <div className="card">
            <div className="controls">Example (coding family):
              <select value={lab} onChange={(e) => setLab(e.target.value)}>{LABELS.map((l) => <option key={l}>{l}</option>)}</select>
              <span className="muted">red rows = ground-truth evidence steps</span></div>
            <div className="grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <div><h4>Canonical (validator-private)</h4><Steps steps={ex.trajectory.steps} evidence={ex.trajectory.evidence} /></div>
              <div><h4>Perturbed variant (what a miner sees)</h4><Steps steps={ex.variant.steps} evidence={ex.trajectory.evidence} perm={ex.perm} /></div>
            </div>
            <p className="muted">Perturbations: {D.perturbation_families.join(", ")}. Tool names and identifiers are renamed per query, thoughts are paraphrased, independent steps reordered, and timestamps rescaled; the label and evidence are unchanged.</p>
          </div>
        </>
      );
    }}</Load>
  );
}
