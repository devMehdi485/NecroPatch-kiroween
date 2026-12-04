import React, { useEffect, useRef, useState } from "react";

type Row = { provider: string; title: string; status: string; id?: string; error?: string };
type Api = (path: string, body?: unknown) => Promise<any>;
const cache = "necropatch.demo.v1";

function restore(): Row[] {
  try {
    const data = JSON.parse(sessionStorage.getItem(cache) || "[]");
    return Array.isArray(data) ? data.map((row: Row) => row.id ? row : {...row, status: "Interrupted"}) : [];
  } catch { return []; }
}

export default function Demo({ api, specimens }: { api: Api; specimens: {id:string,example:string}[] }) {
  const [rows, setRows] = useState<Row[]>(restore);
  const [starting, setStarting] = useState(false);
  const lock = useRef(false);
  const running = rows.some(row => ["queued", "running", "cancelling"].includes(row.status));
  useEffect(() => { sessionStorage.setItem(cache, JSON.stringify(rows)); }, [rows]);
  useEffect(() => {
    if (!running) return;
    let active = true;
    const timer = window.setTimeout(async () => {
      const results = await Promise.all(rows.map(async row => {
        if (!row.id || !["queued", "running", "cancelling"].includes(row.status)) return row;
        try {
          const result = await api("runs/" + row.id);
          return {...row, status: result.status === "complete" ? result.report.verdict : result.status, error: result.report.error};
        } catch (err) { return {...row, error: String(err)}; }
      }));
      if (active) setRows(results);
    }, 1000);
    return () => { active = false; clearTimeout(timer); };
  }, [rows, running, api, starting]);
  async function start() {
    if (lock.current || running) return;
    lock.current = true;
    setStarting(true);
    const batch = specimens.map(({id,example}) => ({provider:id, title:example[0].toUpperCase()+example.slice(1), status: "Preparing"}));
    setRows(batch);
    const results = await Promise.all(batch.map(async row => {
      try {
        const p = await api("specimens/" + row.provider, {});
        const run = await api("runs", {project: p.id, provider: row.provider, workflow: p.workflow});
        return {...row, id: run.id, status: "queued"};
      } catch (err) { return {...row, status: "Could not start", error: String(err)}; }
    }));
    setRows(results);
    setStarting(false);
    lock.current = false;
  }
  return <section className="demo"><div><h2>Live migration demo</h2><p>Replay a payment, split an allocation, and submit a checkout in isolated runtimes.</p></div>
    <button className="primary" disabled={!specimens.length || starting || running} onClick={start}>{starting ? "Preparing specimens…" : running ? "Comparisons running…" : "Run All "+specimens.length+" Specimens"}</button>
    {rows.length > 0 && <div className="demo-results" aria-live="polite">{rows.map(row => <article key={row.provider}>
      <strong>{row.title}</strong><span className={"status " + (row.status === "matched" ? "pass" : "")}>{row.status}</span>
      {row.id && <a href={"#/run/" + row.id}>Inspect comparison</a>}{row.error && <small>{row.error}</small>}
    </article>)}</div>}</section>;
}
