import React, {useEffect, useState} from "react";
import {Badge} from "./Evidence";

type Data = Record<string, any>;
type Api = (path: string, body?: unknown) => Promise<any>;

export function Waves({report}: {report: Data}) {
  if (!report.waves?.length) return null;
  return <section className="paper">
    <div className="paperhead"><h2>Dependency waves</h2><small>{report.wave_plan?.length || 0} waves · leaves first</small></div>
    <p className="wave-diagnosis">{report.wave_diagnosis}</p>
    <div className="table-scroll"><table>
      <thead><tr><th>Stage</th><th>Files migrated in this stage</th><th>Verdict</th><th>First difference</th></tr></thead>
      <tbody>{report.waves.map((w: Data) => <tr key={w.stage}>
        <td><strong>{w.stage}</strong></td>
        <td>{w.files.length ? w.files.join(", ") : "None: legacy source on the target runtime"}</td>
        <td><Badge value={w.verdict}/></td>
        <td><code>{w.error || w.changes?.[0]?.path || "—"}</code></td>
      </tr>)}</tbody>
    </table></div>
  </section>;
}

export function Delivery({id, report, status, api, onError, onUpdate}: {id: string; report: Data; status: string; api: Api; onError: (s: string) => void; onUpdate: (run: Data) => void}) {
  const [caps, setCaps] = useState<Data>({});
  const [busy, setBusy] = useState(false);
  useEffect(() => { api("capabilities").then(setCaps).catch(() => setCaps({})); }, [api]);
  const final = report.attempts?.[report.attempts.length - 1];
  const pr = report.pull_request;
  const ready = status === "complete" && report.verdict === "matched";
  async function open() {
    setBusy(true);
    try { await api("runs/" + id + "/pull-request", {}); onUpdate(await api("runs/" + id)); }
    catch (e: any) { onError(e.message); }
    finally { setBusy(false); }
  }
  return <section className="panel delivery">
    <h2>Delivery</h2>
    {report.repair_error && <p className="alert">Model repair stopped: {report.repair_error}</p>}
    {final?.origin === "model" && <p>Attempt {final.number} was proposed by <code>{final.model_provider || "model"}:{final.model}</code> and verified on the target runtime.{final.rationale ? " Rationale: " + final.rationale : ""}</p>}
    <p className="hint">The replay bundle includes a shadow-traffic kit (<code>shadow/</code>): a comparator proxy and an nginx edge configuration for a strangler-fig cutover after 10,000 matching production requests.</p>
    {pr ? <p>Pull request <a href={pr.url} target="_blank" rel="noreferrer">#{pr.number}</a> on branch <code>{pr.branch}</code> · autopsy report {pr.comment ? <a href={pr.comment} target="_blank" rel="noreferrer">posted</a> : "posted"}.</p>
      : caps.github_pull_requests
        ? <button disabled={!ready || busy} onClick={open}>{busy ? "Opening pull request…" : "Open GitHub pull request"}</button>
        : <p className="hint">GitHub delivery needs a project imported from a pinned GitHub revision and <code>NECROPATCH_GITHUB_TOKEN</code> on the server.</p>}
  </section>;
}
