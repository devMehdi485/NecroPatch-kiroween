import React, {useEffect, useState} from "react";
import {Badge} from "./Evidence";
import {duration, isActive} from "./runTiming";

export type HistoryRun = {id: string; project: string; status: string; created: number};
export type HistoryProject = {id: string; name: string; origin: string; created: number};
type Evidence = {verdict: string; hash: string};
type Props = {
  rows: HistoryRun[];
  projects: HistoryProject[];
  api: (path: string) => Promise<{report: {verdict: string; snapshot: string}}>;
  title?: string;
};

export default function RunHistory({rows, projects, api, title = "Run history"}: Props) {
  const [page, setPage] = useState(0);
  const [details, setDetails] = useState<Record<string, Evidence>>({});
  const last = Math.max(0, Math.ceil(rows.length / 8) - 1);
  const current = Math.min(page, last);
  const visible = rows.slice(current * 8, current * 8 + 8);
  const signature = visible.map(run => run.id + ":" + run.status).join(",");

  useEffect(() => {
    let live = true;
    async function load() {
      const entries = await Promise.all(visible.map(async run => {
        try {
          const {report} = await api("runs/" + run.id);
          return [run.id, {verdict: report.verdict, hash: report.snapshot}];
        } catch {
          return [run.id, {verdict: "Unavailable", hash: ""}];
        }
      }));
      if (live) setDetails(Object.fromEntries(entries));
    }
    load();
    return () => { live = false; };
  }, [signature, api]);

  return <section className="paper history">
    <div className="paperhead"><h2>{title}</h2><small>{rows.length} comparisons</small></div>
    <div className="table-scroll"><table>
      <thead><tr>
        <th>Repository</th><th>Status</th><th>Verdict</th><th>Source SHA</th>
        <th>Duration</th><th aria-label="Open comparison"/>
      </tr></thead>
      <tbody>{visible.map(run => {
        const evidence = details[run.id];
        const timing = duration(run);
        const name = projects.find(project => project.id === run.project)?.name || "Comparison";
        return <tr key={run.id}>
          <td><strong>{name}</strong><small>{new Date(run.created * 1000).toLocaleString()}</small></td>
          <td>{run.status}</td>
          <td>{isActive(run.status) ? "Pending" : evidence ? <Badge value={evidence.verdict}/> : "…"}</td>
          <td><code title={evidence?.hash}>{evidence?.hash?.slice(0, 10) || "—"}</code></td>
          <td title={timing.title}><code>{timing.text}</code></td>
          <td><a aria-label={"Open comparison " + run.id} href={"#/run/" + run.id}>Open ↗</a></td>
        </tr>;
      })}{!rows.length && <tr><td colSpan={6}>No comparisons yet. Run a specimen to see its evidence here.</td></tr>}</tbody>
    </table></div>
    {last > 0 && <div className="pager">
      <button disabled={!current} onClick={() => setPage(current - 1)}>Previous</button>
      <small>{current + 1} / {last + 1}</small>
      <button disabled={current === last} onClick={() => setPage(current + 1)}>Next</button>
    </div>}
  </section>;
}
