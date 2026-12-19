import { Load, Table } from "./common";

export default function Testnet() {
  return (
    <Load name="summary.json">{(S: any) => (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Testnet plan <span className="badge warn">{S.testnet.status}</span></h2>
        <p className="prose">{S.testnet.summary}</p>
        <Table head={["#", "who", "step", "cost", "command / where"]} rows={S.testnet.steps.map((s: any, i: number) => [i + 1, s.who, s.step, s.cost, <code>{s.command}</code>])} />
        <h4>The code seam</h4>
        <p className="prose">{S.testnet.seam}</p>
      </div>
    )}</Load>
  );
}
