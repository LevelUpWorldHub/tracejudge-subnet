import { f3, ms, pct } from "../lib";
import { Load, Sim, Table } from "./common";

export default function Attacks() {
  return (
    <>
      <Load name="copying.json">{(C: any) => {
        const tags = Object.keys(Object.values(C.results)[0] as any);
        return (
          <div className="card">
            <h2 style={{ marginTop: 0 }}>Relay copying <Sim /></h2>
            <p className="prose">A copier forwards each validator query to a strong miner (oracle 0.90) and returns its answer. Incentive share, last 10 epochs.</p>
            <Table head={["config", ...tags]} rows={Object.entries(C.results).map(([k, v]: any) => [k, ...tags.map((t) => ms(v[t]))])} />
            <p className="muted">The draft's rule ("byte-identical answers all score 0") lets a copier wipe out its victim. A stochastic victim defeats answer matching, so dedupe alone
              still leaves the copier a share. Miner-side authentication does stop relaying: answer only btauth-signed requests from validator hotkeys.</p>
          </div>
        );
      }}</Load>
      <Load name="sybil.json">{(S: any) => (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Sybil: one model on k hotkeys <Sim /></h2>
          <Table head={["duplicate rule", ...Object.keys(S.by_k.none).map((k) => `k=${k}`)]}
            rows={Object.entries(S.by_k).map(([m, v]: any) => [m, ...Object.values(v).map((x: any) => ms(x))])} />
          <h4>…and with noise to dodge detection (k=4, earliest_canonical)</h4>
          <Table head={["noise ε", "operator share", "clone validator score"]}
            rows={Object.entries(S.noise).sort((a, b) => +a[0] - +b[0]).map(([e, v]: any) => [e, ms(v.operator_share), ms(v.clone_raw_score, f3)])} />
          <p className="muted">Exact clones are caught, but blending in a few percent of random noise is enough to evade detection at almost no cost in score. Answer-similarity dedupe is not a Sybil defence;
            the registration burn per hotkey is.</p>
        </div>
      )}</Load>
      <Load name="twins.json">{(T: any) => {
        const tags = Object.keys(T.results.none.shares);
        return (
          <div className="card">
            <h2 style={{ marginTop: 0 }}>False positives: independent honest twins <Sim /></h2>
            <p className="prose">{T.setup}.</p>
            <Table head={["duplicate rule", "rounds flagged as duplicates", ...tags]}
              rows={Object.entries(T.results).map(([m, v]: any) => [m, ms(v.link_rate), ...tags.map((t) => ms(v.shares[t]))])} />
            <p className="muted">Once a task saturates, honest models converge on the same answers, and every duplicate rule punishes them. This is why v1 keeps answer-similarity as a monitoring signal only.</p>
          </div>
        );
      }}</Load>
      <Load name="memorization.json">{(M: any) => (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Memorising a leaked pool <Sim /></h2>
          <p className="prose">{M.note}. Incentive share over the last 5 of {M.epochs} epochs.</p>
          <Table head={["perturbation", "refresh/epoch", "leak", "exact memoriser", "fuzzy memoriser", "learned", "oracle 0.80"]}
            rows={M.results.map((r: any) => [r.perturbation ? "on" : "off", pct(r.refresh, 0), pct(r.leak, 0), ms(r.shares.exact_memorizer), ms(r.shares.fuzzy_memorizer), ms(r.shares.learned), ms(r.shares["oracle_0.80"])])} />
          <p className="muted">Perturbation kills exact lookup but not nearest-neighbour lookup. Only refreshing the pool erodes a leak.</p>
        </div>
      )}</Load>
    </>
  );
}
