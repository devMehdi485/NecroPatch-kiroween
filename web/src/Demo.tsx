import React, { useEffect, useRef, useState } from "react";

import {createPortal} from "react-dom";
import {Badge} from "./Evidence";

type Row = { provider: string; title: string; status: string; id?: string; error?: string };
type Api = (path: string, body?: unknown) => Promise<any>;
const cache = "necropatch.demo.v1";

function restore(): Row[] {
  try {
    const data = JSON.parse(sessionStorage.getItem(cache) || "[]");
    return Array.isArray(data) ? data.map((row: Row) => row.id ? row : {...row, status: "Interrupted"}) : [];
  } catch { return []; }
}

export default function Demo({ api, specimens, outlet, onStart }: { outlet:HTMLElement|null;onStart:()=>void;api: Api; specimens: {id:string,example:string}[] }) {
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
    onStart();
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
  const label = "Run Full Demo (" + specimens.length + " Specimens)";
  return <><button className="launch" aria-label={label + " · Run All " + specimens.length + " Specimens"} disabled={!specimens.length||starting||running} onClick={start}>
    <span aria-hidden="true">▷</span>{starting?"Preparing specimens…":running?"Comparisons running…":label}</button>
    {outlet && rows.length>0 && createPortal(<div className="demo-results" aria-live="polite">{rows.map(row=><article key={row.provider}>
      <strong>{row.title}</strong><Badge value={row.status}/>{row.id&&<a href={"#/run/"+row.id}>Inspect comparison ↗</a>}{row.error&&<small>{row.error}</small>}
    </article>)}</div>,outlet)}</>;
}
