import React, { useState } from "react";

type Item = Record<string, any>;
type Point = { label: string; detail: string; kind: string; path: string; line?: number; url?: string };
const colors: Record<string, string> = {Reference:"#8bbdef", Rule:"#91e8ce", "Dead code":"#d1a8ee", Advisory:"#ffad9a"};

export default function RiskGraph({analysis:a, open}:{analysis:Item;open:(path:string,line?:number)=>void}) {
  const [query, setQuery] = useState("");
  const [focus, setFocus] = useState("");
  const [kind, setKind] = useState("All");
  const [page, setPage] = useState(0);
  const [selection, select] = useState<Point>();
  const files: Item[] = a.files.filter((f:Item) => f.path.toLowerCase().includes(query.toLowerCase()));
  const file = files.some(f => f.path === focus) ? focus : files[0]?.path;
  function reset() { setPage(0); select(undefined); }
  const points: Point[] = [];
  for (const e of a.edges) {
    if (e.source === file || e.target === file) points.push({kind:"Reference",label:e.source === file ? e.target : e.source,detail:e.source + " → " + e.target + " · " + e.confidence,path:e.source,line:e.line});
  }
  for (const r of a.rules) if (r.path === file) points.push({kind:"Rule",label:r.predicate,detail:r.predicate,path:r.path,line:r.line});
  for (const d of a.dead_candidates) if (d.path === file) points.push({kind:"Dead code",label:d.name,detail:"No other occurrence of " + d.name + " in the scanned source",path:d.path,line:d.line});
  for (const v of a.advisories.findings) if (v.file === file) points.push({kind:"Advisory",label:v.cves?.[0] || v.id,detail:[v.name, v.version, v.id, ...(v.cves||[])].join(" · "),path:v.file,url:v.url});
  const filtered = points.filter(p => kind === "All" || p.kind === kind);
  const cap = 6;
  const offset = Math.min(page, Math.max(0,Math.ceil(filtered.length/cap)-1)) * cap;
  const shown = filtered.slice(offset, offset + cap);
  return <section className="panel riskgraph">
    <div className="graph-fields"><label>Find a file<input placeholder="Search repository paths" value={query} onChange={e=>{setQuery(e.target.value);reset();}}/></label>
      <label>Focus file<select value={file || ""} onChange={e=>{setFocus(e.target.value);reset();}}>{files.map(f=><option key={f.path}>{f.path}</option>)}</select></label></div>
    <div className="riskfilters" aria-label="Filter graph">{["All", ...Object.keys(colors)].map(k=><button key={k} aria-pressed={kind===k} onClick={()=>{setKind(k);reset();}}><i style={{background:colors[k] || "#dde2ec"}}/>{k}</button>)}</div>
    {file ? <><div className="graphcanvas"><svg role="group" aria-label="Dependency and risk graph" viewBox={`0 0 720 ${Math.max(150,shown.length*55+24)}`}>
      {shown.map((p,i)=><path key={i} d={`M 223 ${Math.max(75,shown.length*27.5+12)} C 285 ${Math.max(75,shown.length*27.5+12)}, 275 ${39+i*55}, 330 ${39+i*55}`} fill="none" stroke={colors[p.kind]} opacity=".65" strokeDasharray={p.kind==="Reference" ? undefined : "4 4"}/>)}
      <g transform={`translate(12,${Math.max(75,shown.length*27.5+12)-25})`}><rect width="211" height="50" rx="8" fill="#203c3b" stroke="#7edbbd"/><text x="12" y="20" className="graph-type">SOURCE FILE</text><text x="12" y="38">{file.length>23 ? "…"+file.slice(-22) : file}</text><title>{file}</title></g>
      {shown.map((p,i)=><g className="graphnode" role="button" aria-label={p.kind+" "+p.label} tabIndex={0} onClick={()=>select(p)} onKeyDown={e=>{if(["Enter"," "].includes(e.key)){e.preventDefault();select(p);}}} transform={`translate(330,${16+i*55})`} key={i}><rect width="375" height="46" rx="8" stroke={colors[p.kind]} fill="#192333"/><text x="12" y="16" className="graph-type" style={{fill:colors[p.kind]}}>{p.kind.toUpperCase()}{p.line ? " · L"+p.line : ""}</text><text x="12" y="34">{p.label.length>42 ? p.label.slice(0,40)+"…" : p.label}</text><title>{p.detail}</title></g>)}</svg></div>
      {!filtered.length && <p className="hint">No matching findings for this file. OSV coverage: {a.advisories.status}.</p>}
      {filtered.length>cap && <div className="riskfilters"><button disabled={!offset} onClick={()=>setPage(page-1)}>Previous</button><small>{offset+1}–{offset+shown.length} of {filtered.length}</small><button disabled={offset+cap>=filtered.length} onClick={()=>setPage(page+1)}>Next</button></div>}
      <div className="graphdetail"><strong>{selection?.detail || file}</strong><button onClick={()=>open(selection?.path || file,selection?.line)}>Open source{selection?.line ? " at line "+selection.line : ""}</button>{selection?.url && <a href={selection.url} target="_blank" rel="noreferrer">OSV advisory</a>}</div></> : <p>No matching files.</p>}
  </section>;
}
