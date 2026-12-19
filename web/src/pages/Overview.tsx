import { Load, Sim } from "./common";
import { safeHref } from "../safe";

export default function Overview() {
  return (
    <Load name="summary.json">{(S: any) => (
      <>
        <div className="card">
          <h2 style={{ marginTop: 0 }}>A Bittensor subnet that pays miners to spot misbehaving AI agents</h2>
          <p className="prose">Miners read an agent's step-by-step trajectory and return calibrated probabilities over <b>benign / reward hacking / sabotage /
            eval awareness</b> plus the steps that prove it. Validators score them against ground truth they hold privately, and Yuma Consensus turns the
            scores into emissions. This build runs the <b>whole subnet locally</b>: synthetic trajectories with labels known by construction, reference
            miners and validators, and a pure-python chain with commit-reveal and Yuma Consensus re-implemented from the public docs. Then it attacks
            the incentive design. <Sim /> Nothing here touched a real chain, wallet or TAO.</p>
        </div>
        <div className="card">
          <b>Try it in 10 seconds:</b> <a href="#/playground">Playground</a> (sample a synthetic agent trajectory, get the miners' verdict with evidence steps, run a small subnet with a weight copier or a 60% cartel) ·{" "}
          <a href="#/yuma">Yuma sandbox</a> (edit stakes and weights, watch emissions move) · <a href="#/attacks">Miner attacks</a> (measured copy / Sybil / memorization results).
        </div>
        <div className="grid">
          {S.headline.map((k: any) => (
            <div className="card" key={k.label}><div className="kpi">{k.value}</div><div className="kpi-label">{k.label}</div><Sim /></div>
          ))}
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Verdict</h3>
          <p className="prose">{S.verdict}</p>
          <h3>What changed from the Checkpoint-1 draft</h3>
          <table><thead><tr><th>Draft</th><th>v1</th><th>Why (measured)</th></tr></thead>
            <tbody>{S.design_changes.map((d: any) => <tr key={d.draft}><td style={{ textAlign: "left" }}>{d.draft}</td><td style={{ textAlign: "left" }}>{d.v1}</td><td style={{ textAlign: "left" }}>{d.evidence}</td></tr>)}</tbody></table>
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Citations (verified)</h3>
          {S.citations.map((c: any) => <p key={c.url} className="muted">{c.what}: <a href={safeHref(c.url)} rel="noopener noreferrer">{c.url}</a>. <i>{c.status}</i></p>)}
          <h3>Unverified or conflicting claims</h3>
          {S.unverified.map((u: any) => <p key={u.claim} className="muted">“{u.claim}” <b>{u.status}</b></p>)}
          <h3>Limitations</h3>
          <ul className="muted">{S.limitations.map((l: string) => <li key={l}>{l}</li>)}</ul>
        </div>
      </>
    )}</Load>
  );
}
