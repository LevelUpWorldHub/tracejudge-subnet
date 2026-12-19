import { useEffect, useState } from "react";
import Overview from "./pages/Overview";
import Dataset from "./pages/Dataset";
import Miners from "./pages/Miners";
import Field from "./pages/Field";
import Attacks from "./pages/Attacks";
import Validators from "./pages/Validators";
import YumaSandbox from "./pages/YumaSandbox";
import Localnet from "./pages/Localnet";
import Playground from "./pages/Playground";
import Testnet from "./pages/Testnet";
import Writeup from "./pages/Writeup";
import { BACKEND } from "./data";

const PAGES: [string, string, () => JSX.Element][] = [
  ["overview", "Overview", Overview], ["data", "Trajectories", Dataset], ["miners", "Miners", Miners], ["field", "Subnet run", Field],
  ["attacks", "Miner attacks", Attacks], ["validators", "Validator attacks", Validators], ["yuma", "Yuma sandbox", YumaSandbox],
  ["localnet", "Local chain", Localnet], ["playground", "Playground", Playground], ["testnet", "Testnet plan", Testnet], ["writeup", "Write-up", Writeup],
];

export default function App() {
  const get = () => window.location.hash.replace("#/", "") || "overview";
  const [page, setPage] = useState(get());
  useEffect(() => { const f = () => setPage(get()); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  const Page = (PAGES.find((p) => p[0] === page) ?? PAGES[0])[2];
  return (
    <>
      <header>
        <h1>TraceJudge</h1>
        {PAGES.map(([id, label]) => <a key={id} href={`#/${id}`} className={page === id ? "active" : ""}>{label}</a>)}
        <span className="muted" style={{ marginLeft: "auto" }}>{BACKEND ? <>backend: {BACKEND}<span className="badge">live</span></> : <>static mode<span className="badge">committed results</span></>}<span className="badge warn">simulated chain</span></span>
      </header>
      <main><Page /></main>
    </>
  );
}
