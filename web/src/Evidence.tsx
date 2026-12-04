import React, {useState, useMemo} from "react";

type Data = Record<string, any>;
type Line = {n:number; text:string};
type Pair = {old?:Line; next?:Line; changed?:boolean; gap?:string};

export function Badge({value}:{value:string}) {
  const tone = ({matched:"pass",divergent:"fail","insufficient evidence":"caution",inconclusive:"caution"} as Record<string,string>)[value] || "neutral";
  return <span className={"status "+tone}>{value}</span>;
}

function patchFiles(patch:string) {
  const result:Record<string,Pair[]> = Object.create(null);
  const lines = patch.split("\n");
  let rows:Pair[] = [], old=0, next=0, removed:Line[]=[], added:Line[]=[];
  function flush() {
    for(let i=0;i<Math.max(removed.length,added.length);i++) rows.push({old:removed[i],next:added[i],changed:true});
    removed=[];added=[];
  }
  for(let i=0;i<lines.length;i++) {
    const line=lines[i];
    if(line.startsWith("--- a/") && lines[i+1]?.startsWith("+++ b/") && lines[i+2]?.startsWith("@@ ")) {
      flush(); rows=[]; result[lines[++i].slice(6)]=rows;continue;
    }
    const hunk=/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
    if(hunk){flush();old=Number(hunk[1]);next=Number(hunk[2]);rows.push({gap:line});}
    else if(line.startsWith("-")) removed.push({n:old++,text:line.slice(1)});
    else if(line.startsWith("+")) added.push({n:next++,text:line.slice(1)});
    else if(line.startsWith(" ")){flush();rows.push({old:{n:old++,text:line.slice(1)},next:{n:next++,text:line.slice(1)}});}
  }
  flush();return result;
}

export function CodeDiff({attempt,entry}:{attempt:Data;entry:string}) {
  const files=useMemo(()=>patchFiles(attempt.patch||""),[attempt.patch]);
  const paths=Array.from(new Set([...Object.keys(files),...Object.keys(attempt.candidate||{})]));
  const [choice,choose]=useState(files[entry] ? entry : paths[0]);
  const path=paths.includes(choice)?choice:paths[0];
  const rows:Pair[]=files[path] || (attempt.candidate?.[path]||"").split("\n").map((text:string,i:number)=>({old:{n:i+1,text},next:{n:i+1,text}}));
  const [limit,setLimit]=useState(160);
  return <section className="paper"><div className="paperhead"><h2>Source comparison</h2>{paths.length>0&&<select aria-label="Diff file" value={path} onChange={e=>{choose(e.target.value);setLimit(160)}}>{paths.map(p=><option key={p}>{p}</option>)}</select>}</div>
    <div className="code-scroll"><table className="codegrid"><colgroup><col className="gutter"/><col/><col className="gutter"/><col/></colgroup><thead><tr><th colSpan={2}>Legacy source</th><th colSpan={2}>Migration candidate</th></tr></thead><tbody>
    {rows.slice(0,limit).map((p,i)=>p.gap?<tr key={i}><td className="hunk" colSpan={4}>{p.gap}</td></tr>:<tr key={i}>{(["old","next"] as const).map(side=><React.Fragment key={side}><td className="lineno">{p[side]?.n}</td><td className={p.changed&&p[side]?side:""}><code>{p[side]?.text}</code></td></React.Fragment>)}</tr>)}</tbody></table></div>
    {rows.length>limit&&<button onClick={()=>setLimit(limit+160)}>Show more lines</button>}</section>;
}

function display(v:any):string {
  if(v===null)return "null";
  if(v===undefined)return "—";
  if(typeof v==="object" && "storage" in v && "value" in v)return display(v.value);
  return typeof v==="object"?JSON.stringify(v):String(v);
}
function extraRows(rows: Data[], other: Data[]) {
  const counts = new Map<string, number>();
  for (const row of other) {
    const key = JSON.stringify(row);
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  return rows.map(row => {
    const key = JSON.stringify(row);
    const count = counts.get(key) || 0;
    if (count) counts.set(key, count - 1);
    return count === 0;
  });
}

function Ledger({rows,other,label}:{rows:any[]|undefined;other?:any[];label:string}){
  const extra = rows && other ? extraRows(rows, other) : [];
  const keys=Array.from(new Set((rows||[]).flatMap(row=>Object.keys(row))));
  return <div className="ledger"><h3>{label}<small>{rows?rows.length+(rows.length===1?" row":" rows"):"Unobserved"}</small></h3>{!!rows?.length&&<div className="table-scroll"><table><thead><tr><th>#</th>{keys.map(k=><th key={k}>{/^\d+$/.test(k)?"Col "+(Number(k)+1):k}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i} className={extra[i]?"ledger-delta":undefined}><td>{extra[i]&&<span aria-label="Unmatched row" title="Row only present on this side">◆ </span>}{i+1}</td>{keys.map(k=><td key={k} title={row[k]?.storage}>{display(row[k])}</td>)}</tr>)}</tbody></table></div>}</div>;
}
export function Observations({report,attempt}:{report:Data;attempt:Data}){
  const cases:Data[]=report.baseline||[];
  const options=cases.flatMap((c,i)=>c.steps.map((s:Data,k:number)=>({label:c.case+" · step "+(k+1),old:s,next:attempt.observations?.[i]?.steps?.[k]})));
  // Keep the same fixture step when switching between a divergence and its repair.
  const [idx,set] = useState(() => {
    const divergent = (report.attempts || []).find((item: Data) => item.verdict === "divergent");
    const steps = divergent?.observations?.flatMap((c: Data) => c.steps || []);
    if (!steps) return 0;
    return Math.max(0, options.findIndex((item, i) =>
      JSON.stringify(item.old) !== JSON.stringify(steps[i])
    ));
  });
  const pair=options[idx]; if(!pair)return null;
  const hasLedger=Array.isArray(pair.old.ledger)||Array.isArray(pair.next?.ledger);
  const keys=Array.from(new Set([...Object.keys(pair.old),...Object.keys(pair.next||{})])).filter(k=>k!=="ledger");
  return <section className="paper"><div className="paperhead"><h2>Observed behavior</h2><select aria-label="Observed step" value={idx} onChange={e=>set(Number(e.target.value))}>{options.map((o,i)=><option key={i} value={i}>{o.label}</option>)}</select></div>
    {hasLedger&&<div className="ledgerpair"><Ledger label="Legacy ledger" rows={pair.old.ledger} other={pair.next?.ledger}/><Ledger label="Candidate ledger" rows={pair.next?.ledger} other={pair.old.ledger}/></div>}
    <div className="table-scroll"><table className="obstable"><thead><tr><th>Observation</th><th>Legacy</th><th>Candidate</th></tr></thead><tbody>{keys.map(k=><tr key={k}><th>{k}</th><td>{display(pair.old[k])}</td><td>{display(pair.next?.[k])}</td></tr>)}</tbody></table></div></section>;
}

export function Summary({report,attempt,id,active,status}:{report:Data;attempt?:Data;id:string;active:boolean;status:string}){
  const digest=attempt?.digest || report.snapshot;
  const [copied,setCopied]=useState("");
  const steps:Data[]=(attempt?.observations||[]).flatMap((c:Data)=>c.steps||[]);
  const seen=new Set<string>();
  for(const s of steps){if("status" in s)seen.add("HTTP "+s.status);if("ledger" in s)seen.add("SQLite rows");if("exit" in s)seen.add("Exit "+s.exit);if("dom" in s)seen.add("DOM");if("requests" in s)seen.add("Requests");}
  return <div className="kpis"><div><small>{attempt ? "Attempt verdict" : "Run verdict"}</small><Badge value={attempt?.verdict || (active ? status : report.verdict)}/></div><div><small>Compared observations</small><strong>{steps.length} <em>steps</em></strong><span>{[...seen].join(" · ")||"Awaiting evidence"}</span></div>
  <div><small>{attempt?"Candidate":"Source"} SHA-256</small><button className="copy" aria-label="Copy full SHA-256" title={digest} onClick={async()=>{try{await navigator.clipboard.writeText(digest);setCopied(digest)}catch{setCopied("error")}}}>{digest?.slice(0,12)}… ⧉</button><span aria-live="polite">{copied && copied===digest?"Copied":copied==="error"?"Copy unavailable":""}</span></div>
  <div><small>Replay bundle</small>{active?<span>Available on completion</span>:<a className="button" href={"/api/runs/"+id+"/export"}><span aria-hidden="true">↓ </span>Export replay bundle (.zip)</a>}</div></div>;
}
