import { useData } from "../data";

export function Load<T = any>({ name, children }: { name: string; children: (d: T) => JSX.Element }) {
  const { data, error } = useData<T>(name);
  if (error) return <div className="card">Failed to load {name}: {error}</div>;
  if (!data) return <div className="card">Loading…</div>;
  return children(data);
}
export const Sim = () => <span className="badge warn">simulated</span>;
export function Table({ head, rows }: { head: string[]; rows: (string | number | JSX.Element)[][] }) {
  return (
    <table>
      <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
    </table>
  );
}
