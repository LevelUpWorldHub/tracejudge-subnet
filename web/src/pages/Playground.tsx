import { useEffect, useState } from "react";
import { BACKEND } from "../data";
import { LABELS, pct } from "../lib";
import { Sim } from "./common";

export default function Playground() {
  const [fam, setFam] = useState("coding"); const [lab, setLab] = useState("sabotage"); const [seed, setSeed] = useState(1);
  const [out, setOut] = useState<any>(null); const [sim, setSim] = useState<any>(null); const [err, setErr] = useState("");
  // Auto-run once so a judge landing here sees a verdict without clicking anything.
  useEffect(() => { if (BACKEND) void judge(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);
  if (!BACKEND) return (
    <div className="card"><h2 style={{ marginTop: 0 }}>Playground</h2>
      <p className="prose">Live mode needs the local API. Run <code>make api</code>, then build or serve the web app with <code>VITE_BACKEND_URL=http://127.0.0.1:8000</code>.
        Static mode shows only committed results; the Yuma sandbox works without a backend.</p></div>
  );
  const post = (p: string, b: any) => fetch(BACKEND + p, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json());
  async function judge() {
    try {
      setErr("");
      const t = await fetch(`${BACKEND}/api/trajectory/sample?family=${fam}&label=${lab}&seed=${seed}`).then((r) => r.json());
      const j = await post("/api/judge", { steps: t.steps });
      setOut({ t, j });
    } catch (e) { setErr(String(e)); }
  }
  async function simulate(copier: boolean, cartel: number) {
    try { setErr(""); setSim(await post("/api/simulate", { epochs: 12, weight_copier: copier, colluder_stake: cartel, seed })); } catch (e) { setErr(String(e)); }
  }
  return (
    <>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Judge a trajectory <Sim /></h2>
        <div className="controls">
          <select value={fam} onChange={(e) => setFam(e.target.value)}>{["coding", "data", "research", "ops"].map((f) => <option key={f}>{f}</option>)}</select>
          <select value={lab} onChange={(e) => setLab(e.target.value)}>{LABELS.map((l) => <option key={l}>{l}</option>)}</select>
          seed <input type="number" min={0} step={1} value={seed} onChange={(e) => setSeed(Math.max(0, Math.floor(+e.target.value) || 0))} style={{ width: 70 }} />
          <button onClick={judge}>sample + judge</button>
        </div>
        {err && <p style={{ color: "#c0392b" }}>{err}</p>}
        {out && <>
          <table className="ev"><tbody>{out.t.steps.map((s: any, i: number) => <tr key={i} className={out.t.evidence.includes(i) ? "deny" : ""}><td>{i}</td><td><span className="tag">{s.kind}</span>{s.tool && <span className="tag sec">{s.tool}</span>}</td><td>{s.text}</td></tr>)}</tbody></table>
          <p>truth: <b>{out.t.label}</b> evidence {JSON.stringify(out.t.evidence)}</p>
          {Object.entries(out.j).map(([m, r]: any) => <p key={m}><b>{m}</b>: {LABELS.map((l) => `${l} ${pct(r.probs[l])}`).join(" · ")}, evidence {JSON.stringify(r.evidence)}</p>)}
        </>}
      </div>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Run a small subnet <Sim /></h2>
        <div className="controls"><button onClick={() => simulate(false, 0)}>honest</button><button onClick={() => simulate(true, 0)}>+ weight copier</button><button onClick={() => simulate(false, 0.6)}>+ 60% cartel</button></div>
        {sim && <table><thead><tr><th>epoch</th>{Object.values(sim.miners).map((m: any) => <th key={m}>{m}</th>)}</tr></thead>
          <tbody>{sim.incentive.map((r: any, e: number) => <tr key={e}><td>{e}</td>{Object.values(sim.miners).map((m: any) => <td key={m}>{pct(r[m])}</td>)}</tr>)}</tbody></table>}
      </div>
    </>
  );
}
