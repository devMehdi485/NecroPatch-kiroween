import React,{useEffect,useRef,useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";
import Demo from "./Demo";
import RiskGraph from "./RiskGraph";
import "./forensics.css";
import {Badge,Summary,Observations,CodeDiff} from "./Evidence";
import RunHistory, {type HistoryRun, type HistoryProject} from "./RunHistory";
import "./workspace.css";
import {observeRun,trackSubmission} from "./runTiming";
import {Waves,Delivery} from "./Delivery";

type Obj=Record<string,any>;
type Provider={id:string,label:string,legacy:string,target:string,example:string,browser:boolean,demo:boolean,architecture:string,images:string[],template?:Obj};
const j=(v:any)=>JSON.stringify(v,null,2);
async function api(path:string,body?:any, signal?:AbortSignal){
  const res=await fetch("/api/"+path,body===undefined?{signal}:{method:"POST",headers:{"Content-Type":"application/json","X-Necropatch":"workbench"},body:JSON.stringify(body)});
  const data=await res.json();if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:j(data));if (path === "runs" && body !== undefined) trackSubmission(data.id);
  else if (Array.isArray(data) && path.split("?")[0] === "runs") data.forEach(observeRun);
  else if (path.startsWith("runs/") && data.status) observeRun(data);
  return data;
}
const icons:Record<string,string>={lab:"M3 16h4l3-11 4 15 3-10 2 6h3",folder:"M3 6h7l2 3h9v11H3z",grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",runs:"M3 12h4l3-7 4 14 3-7h4",add:"M12 4v16M4 12h16",branch:"M6 4v15M6 15c8 0 12-3 12-11",file:"M6 2h8l4 4v16H6z M14 2v5h4",code:"m8 7-5 5 5 5m8-10 5 5-5 5",play:"m7 4 13 8-13 8z",layers:"m2 8 10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5",check:"m3 12 6 6L21 5",box:"m2 7 10-5 10 5v10l-10 5-10-5z M2 7l10 5 10-5 M12 12v10"};
function Icon({name,size=18}:{name:string,size?:number}){return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]||icons.file}/></svg>}
function go(s:string){location.hash=s}
function useRoute(){const [r,set]=useState(location.hash.slice(1)||"/");useEffect(()=>{const f=()=>set(location.hash.slice(1)||"/");window.addEventListener("hashchange",f);return()=>window.removeEventListener("hashchange",f)},[]);return r.split("/").filter(Boolean)}
const Status=({v}:{v:string})=><Badge value={v}/>;
function Empty({children}:{children:React.ReactNode}){return <div className="empty">{children}</div>}
function App(){
 const [providers,P]=useState<Provider[]>([]),[projects,U]=useState<HistoryProject[]>([]),[runs,R]=useState<HistoryRun[]>([]),[error,E]=useState(""),[modal,M]=useState(false),[busy,B]=useState(false);
 const [section,id]=useRoute();
 const [health,setHealth]=useState("Connecting"),[importKind,setKind]=useState("Folder"),[outlet,setOutlet]=useState<HTMLDivElement|null>(null);
 function openImport(kind="Folder"){setKind(kind);M(true)}
 const refresh=async()=>{const [p,u,r]=await Promise.all([api("providers"),api("projects"),api("runs")]);P(p);U(u);R(r)};
 useEffect(()=>{
   let live=true,t:number;const controller=new AbortController();
   async function sync(){try{const [p,u,r]=await Promise.all(["providers","projects","runs"].map(path=>api(path,undefined,controller.signal)));if(live){P(p);U(u);R(r);setHealth("API online")}}catch{if(live)setHealth("API offline")}finally{if(live)t=window.setTimeout(sync,10000)}}
   sync();return()=>{live=false;controller.abort();clearTimeout(t)}
 },[section,id]);
 async function example(p:Provider){B(true);try{const proj=await api("specimens/"+p.id,{});await refresh();go("/project/"+proj.id)}catch(e:any){E(e.message)}finally{B(false)}}
 const navigate=(s:string)=>{E("");go(s)};
 const featured=providers.filter(p=>p.demo).sort((a,b)=>["invoice","allocation","checkout"].indexOf(a.example)-["invoice","allocation","checkout"].indexOf(b.example));
 const extras=providers.filter(p=>!p.demo&&p.architecture!=="service");
 const captions:Record<string,string>={invoice:"One receipt. Two ledger postings.",allocation:"Integer shares drift after division.",checkout:"A second order behind one confirmation."};
 return <div className="shell"><header className="topbar"><a className="brand" href="#/"><span className="brandmark"><Icon name="lab" size={22}/></span>NecroPatch</a>
 <nav aria-label="Workspace">{[["Overview","/"],["Repositories","/repositories"],["Run history","/history"]].map(([name,path])=><button key={name} className={(!section&&path==="/"||path==="/"+section||section==="run"&&path==="/history"||section==="project"&&path==="/repositories")?"selected":""} onClick={()=>navigate(path)}>{name}</button>)}</nav>
 <span className={"health "+(health==="API online"?"online":"")} role="status"><i/>{health}</span><Demo api={api} specimens={featured} outlet={outlet} onStart={()=>navigate("/")}/></header><main>
 {error&&<div role="alert" className="alert">{error}<button onClick={()=>E("")}>Dismiss</button></div>}
 <div className="content">
 {!section&&health==="Connecting"&&<Empty>Connecting to the workbench…</Empty>}
 {!section&&health!=="Connecting"&&<div className="pagetitle"><div><h1>Migration workbench</h1><p className="subtitle">Import a repository or verify a sample migration.</p></div></div>}
 {!section&&<div ref={setOutlet}/>}
 {!section&&health!=="Connecting"&&<>
 <section className="intake"><div className="importsymbol"><Icon name="folder" size={24}/></div><div><h2>Import repository</h2><p>Analyze a local snapshot or a pinned revision.</p></div><div className="intake-actions">{[["Folder","Folder"],["ZIP","ZIP archive"],["Pinned GitHub","GitHub SHA"]].map(([kind,label])=><button key={kind} onClick={()=>openImport(kind)}>{label}<span>↗</span></button>)}</div></section>
 <div className="sectionhead"><h2>Runnable specimens</h2><small>{featured.length} demo workflows</small></div>
 <div className="cards">{featured.map((p,i)=><article className={"spec-card specimen-"+i} key={p.id}><div className="spec-top"><span className="specglyph"><Icon name={["layers","branch","code"][i]||"code"} size={24}/></span><span className="langbadge">{p.legacy} → {p.target}</span></div><h3>{p.example}</h3><p>{captions[p.example]||p.label}</p><button disabled={busy} onClick={()=>example(p)}>Open specimen <span aria-hidden="true">↗</span></button></article>)}</div>
 <RunHistory rows={runs} projects={projects} api={api}/>
 <section className="more"><h2>Additional workflows</h2>{extras.map(p=><button key={p.id} aria-label={"Open specimen · "+p.label} disabled={busy} onClick={()=>example(p)}>{p.label} ↗</button>)}<button disabled={busy} onClick={async()=>{B(true);try{const p=await api("examples/rounding",{});go("/project/"+p.id)}catch(e:any){E(e.message)}finally{B(false)}}}>Credit rounding · model repair ↗</button><button disabled={busy} onClick={async()=>{B(true);try{const p=await api("examples/storefront",{});go("/project/"+p.id)}catch(e:any){E(e.message)}finally{B(false)}}}>Storefront · multi-file journey ↗</button></section></>}
 {section==="repositories"&&<><div className="sectionhead"><h1>Repositories</h1><button onClick={()=>openImport()}>Import repository</button></div><ProjectList rows={projects} title="Imported snapshots"/></>}
 {section==="history"&&<><h1>Run history</h1><RunHistory title="All comparisons" rows={runs} projects={projects} api={api}/></>}
 {section==="project"&&id&&<Project key={id} id={id} providers={providers} onError={e=>E(e)}/>}
 {section==="run"&&id&&<Run key={id} id={id} onError={e=>E(e)}/>}
 </div></main>{modal&&<Import initialKind={importKind} onClose={()=>M(false)} onDone={async(p)=>{M(false);await refresh();go("/project/"+p.id)}}/>}</div>
}
function ProjectList({rows,title="Recent repositories"}:{rows:Obj[],title?:string}){return <section><h2>{title}</h2>{rows.length?<div className="list">{rows.map(p=><button key={p.id} onClick={()=>go("/project/"+p.id)}><Icon name="folder"/><strong>{p.name}</strong><span>{p.origin}</span><time>{new Date(p.created*1000).toLocaleDateString()}</time></button>)}</div>:<Empty>Import a repository or open a specimen to create your first snapshot.</Empty>}</section>}
function Runs({rows,projects=[]}:{rows:Obj[],projects?:Obj[]}){return rows.length?<div className="list">{rows.map(r=><button key={r.id} onClick={()=>go("/run/"+r.id)}><Icon name="runs"/><strong>{projects.find(p=>p.id===r.project)?.name||"Comparison"} <code>{r.id.slice(0,8)}</code></strong><Status v={r.status}/><time>{new Date(r.created*1000).toLocaleString()}</time></button>)}</div>:<Empty>No verification runs yet.</Empty>}
function Import({onClose,onDone,initialKind}:{initialKind:string;onClose:()=>void,onDone:(p:Obj)=>void}){
 const [kind,K]=useState(initialKind),[error,E]=useState(""),[busy,B]=useState(false),[repo,R]=useState(""),[sha,S]=useState("");const input=useRef<HTMLInputElement>(null);
 useEffect(()=>{function esc(e:KeyboardEvent){if(e.key==="Escape"&&!busy)onClose()}window.addEventListener("keydown",esc);return()=>window.removeEventListener("keydown",esc)},[busy]);
 async function load(){B(true);E("");try{let p;
 if(kind==="Pinned GitHub")p=await api("import/github",{repo,commit:sha});
 else{const files=Array.from(input.current?.files||[]);if(!files.length)throw Error("Select a source "+kind.toLowerCase());
 if(kind==="ZIP"){const res=await fetch("/api/import/archive?name="+encodeURIComponent(files[0].name),{method:"POST",headers:{"X-Necropatch":"workbench"},body:files[0]});p=await res.json();if(!res.ok)throw Error(p.detail)}
 else{const data:Record<string,string>={};let size=0;for(const f of files){const path=f.webkitRelativePath.split("/").slice(1).join("/")||f.name;if(/(^|\/)(node_modules|\.git|\.venv|\.deps|__pycache__|\.necropatch|\.env[^/]*)($|\/)/.test(path)||f.size>1048576)continue;const text=await f.text();if(text.includes("\0"))continue;size+=f.size;if(size>16777216)throw Error("Folder exceeds 16 MiB");data[path]=text}p=await api("projects",{name:files[0].webkitRelativePath.split("/")[0]||"Folder",files:data})}}
 await onDone(p)
 }catch(e:any){E(e.message)}finally{B(false)}}
 return <div className="overlay"><div role="dialog" aria-modal="true" aria-label="Import repository" className="dialog"><div className="heading"><h2>Import repository</h2><button aria-label="Close" onClick={onClose} disabled={busy}>×</button></div>
 <div className="tabs">{["Folder","ZIP","Pinned GitHub"].map(s=><button key={s} onClick={()=>{K(s);E("")}} className={kind===s?"sel":""}>{s}</button>)}</div>
 {kind==="Pinned GitHub"?<><label>Public GitHub repository<input value={repo} onChange={e=>R(e.target.value)} placeholder="owner/repository"/></label><label>40-character commit SHA<input value={sha} onChange={e=>S(e.target.value)}/></label></>:<label>Source {kind.toLowerCase()}<input key={kind} type="file" ref={input} {...(kind==="Folder"?{webkitdirectory:"",multiple:true}:{accept:".zip"})}/></label>}
 <p className="hint">Source is indexed locally. Execution is a separate action.</p>{error&&<p className="alert" role="alert">{error}</p>}<button className="primary" onClick={load} disabled={busy}>{busy?"Indexing source…":"Import and analyze"}</button></div></div>
}
function Project({id,providers,onError}:{id:string,providers:Provider[],onError:(s:string)=>void}){
 const [p,P]=useState<Obj>(),[runs,R]=useState<Obj[]>([]),[tab,T]=useState("Analysis"),[file,F]=useState(""),[line,L]=useState(0),[provider,V]=useState(""),[cfg,C]=useState(""),[over,O]=useState("{}"),[busy,B]=useState(false),[model,M]=useState(false);
 const [strategy,S]=useState("single"),[calib,K]=useState(true),[optional,X]=useState(false),[generated,G]=useState<Obj|null>(null);
 async function generate(){B(true);G(null);try{const g=await api("projects/"+id+"/fixtures",{provider,calibrate:calib,include_optional:optional});C(j(g.workflow));G(g)}catch(e:any){onError(e.message)}finally{B(false)}}
 useEffect(()=>{let live=true;Promise.all([api("projects/"+id),api("runs?project="+id)]).then(([p,r])=>{if(!live)return;P(p);R(r);F(Object.keys(p.files)[0]);V(p.provider||"");C(j(p.workflow||{entry:Object.keys(p.files)[0],mode:"cli",cases:[{name:"Example",steps:[{}]}]}))}).catch(e=>onError(e.message));return()=>{live=false}},[id]);
 useEffect(()=>{if(tab==="Source"&&line>0)document.querySelector(".source .highlight")?.scrollIntoView({block:"center"})},[tab,file,line]);
 if(!p)return <Empty>Loading snapshot…</Empty>;const a=p.analysis;
 function source(f:string,l=0){F(f);L(l);T("Source")}
 async function run(){B(true);try{const v=await api("runs",{project:id,provider,workflow:JSON.parse(cfg),overrides:Object.keys(JSON.parse(over)).length?JSON.parse(over):null,allow_model:model,strategy});go("/run/"+v.id)}catch(e:any){onError(e.message)}finally{B(false)}}
 return <><small className="eyebrow">REPOSITORY SNAPSHOT</small><h1>{p.name}</h1><p className="subtitle">{a.files.length} files · {a.symbols.length} symbols · {a.rules.length} candidate rules</p>
 <div className="tabs">{["Analysis","Source","Verification","History"].map(x=><button className={tab===x?"sel":""} onClick={()=>T(x)} key={x}>{x}</button>)}</div>
 {tab==="Analysis"&&<><div className="sectionhead"><h2>Dependency &amp; risk graph</h2><span>{a.edges.length} references</span></div><RiskGraph analysis={a} open={source}/>
 <div className="columns"><section className="panel"><h2>Business rules</h2>{a.rules.length?a.rules.slice(0,100).map((r:Obj,i:number)=><button className="finding" onClick={()=>source(r.path,r.line)} key={i}><code>{r.predicate}</code><small>{r.path} · line {r.line}</small></button>):<p>No branch predicates extracted.</p>}</section>
 <section className="panel"><h2>Dead-code candidates</h2><p className="hint">Names with no other occurrence in parsed files. Dynamic callers need review.</p>{a.dead_candidates.slice(0,50).map((s:Obj,i:number)=><button className="finding" key={i} onClick={()=>source(s.path,s.line)}>{s.name}<small>{s.path} · line {s.line}</small></button>)}</section></div>
 <section className="panel"><div className="sectionhead"><h2>Dependency advisories</h2><button disabled={busy} onClick={async()=>{B(true);try{await api("projects/"+id+"/advisories",{});P(await api("projects/"+id))}catch(e:any){onError(e.message)}finally{B(false)}}}>Check OSV</button></div><p>{a.packages.length} resolved packages · {a.advisories.status}</p>{a.advisories.detail&&<p>{a.advisories.detail}</p>}{a.advisories.findings.map((x:Obj,i:number)=><p key={i}><a href={x.url} target="_blank" rel="noreferrer">{x.id}</a> {(x.cves||[]).join(", ")} · {x.name} {x.version}</p>)}{a.coverage_gaps.map((x:string)=><p className="hint" key={x}>{x}</p>)}{a.skipped?.length>0&&<details><summary>Skipped files ({a.skipped.length})</summary><pre>{a.skipped.join("\n")}</pre></details>}</section></>}
 {tab==="Analysis"&&<RuleReview project={p} update={P} onError={onError}/>}
 {tab==="Source"&&<section className="panel"><label>File<select value={file} onChange={e=>{F(e.target.value);L(0)}}>{a.files.map((f:Obj)=><option key={f.path} value={f.path}>{f.path} · {f.status}</option>)}</select></label><div className="source">{(p.files[file]||"").split("\n").map((s:string,i:number)=><div className={i+1===line?"highlight":""} key={i}><b>{i+1}</b><code>{s||" "}</code></div>)}</div></section>}
 {tab==="Verification"&&<section className="panel"><h2>Verify a migration</h2><label>Runtime adapter<select value={provider} onChange={e=>{const key=e.target.value;V(key);const t=providers.find(v=>v.id===key)?.template;if(t&&(!p.provider||t.entry!==p.workflow?.entry)){const entry=Object.keys(p.files).find(x=>x.endsWith("."+t.entry.split(".").pop()))||t.entry;C(j({...t,entry}))}}}><option value="">Choose an adapter</option>{providers.map(v=><option key={v.id} value={v.id}>{v.legacy} → {v.target}</option>)}</select></label>
 <div className="generator"><button disabled={!provider||busy} onClick={generate}>{busy?"Working…":"Generate fixtures from source"}</button><label className="inline"><input type="checkbox" checked={calib} onChange={e=>K(e.target.checked)}/> Calibrate on the legacy runtime</label><label className="inline"><input type="checkbox" checked={optional} onChange={e=>X(e.target.checked)}/> Include null and missing-key cases</label></div>
 {generated&&<p className="hint" role="status">Generated {generated.workflow.cases.length} cases from {Object.keys(generated.inputs||{}).length} request keys{generated.workflow.table?" · observing SQLite table "+generated.workflow.table:""}{generated.dropped?.length?" · dropped "+generated.dropped.length+" case(s) the legacy runtime cannot run cleanly: "+generated.dropped.map((d:Obj)=>d.case).join(", "):""}.</p>}
 <label>Workflow and fixtures<textarea rows={13} spellCheck={false} value={cfg} onChange={e=>C(e.target.value)}/></label>
 <details><summary>Candidate file overrides</summary><p className="hint">Use a JSON object mapping repository paths to replacement content.</p><textarea aria-label="Candidate overrides" rows={5} value={over} onChange={e=>O(e.target.value)}/></details><label>Migration strategy<select value={strategy} onChange={e=>S(e.target.value)}><option value="single">Single candidate</option><option value="waves">Dependency waves (leaves first)</option></select></label><label className="inline"><input type="checkbox" checked={model} onChange={e=>M(e.target.checked)}/> Allow the configured model to repair the candidate</label><button disabled={!provider||busy} className="primary" onClick={run}><Icon name="play"/> Run verification</button></section>}
 {tab==="History"&&<Runs rows={runs}/>}</>
}
function RuleReview({project,update,onError}:{project:Obj,update:(p:Obj)=>void,onError:(s:string)=>void}){
 const [idx,S]=useState(0),[meaning,M]=useState(""),[disposition,D]=useState("confirmed"),[busy,B]=useState(false);
 const rules=project.analysis.rules;if(!rules.length)return null;
 async function save(){B(true);try{update(await api("projects/"+project.id+"/rules",{...rules[idx],meaning,disposition}));M("")}catch(e:any){onError(e.message)}finally{B(false)}}
 return <details className="panel"><summary>Review a candidate business rule</summary><label>Source predicate<select value={idx} onChange={e=>S(Number(e.target.value))}>{rules.map((r:Obj,i:number)=><option value={i} key={i}>{r.path}:{r.line} · {r.predicate.slice(0,80)}</option>)}</select></label><label>Interpretation<input value={meaning} onChange={e=>M(e.target.value)}/></label><label>Decision<select value={disposition} onChange={e=>D(e.target.value)}><option>confirmed</option><option>corrected</option></select></label><button disabled={busy||!meaning.trim()} onClick={save}>Save interpretation</button>{project.rule_reviews?.map((r:Obj,i:number)=><p key={i}>{r.path}:{r.line} · {r.disposition} · {r.meaning}</p>)}</details>
}
function Run({id,onError}:{id:string,onError:(s:string)=>void}){
 const [r,R]=useState<Obj>(),[idx,I]=useState(-1),[choice,C]=useState("investigate"),[reason,Y]=useState(""),[busy,B]=useState(false);
 useEffect(()=>{let live=true,t:number;async function poll(){try{const d=await api("runs/"+id);if(!live)return;R(d);if(["running","queued","cancelling"].includes(d.status))t=window.setTimeout(poll,800)}catch(e:any){if(live)onError(e.message)}}poll();return()=>{live=false;clearTimeout(t)}},[id]);
 if(!r)return <Empty>Loading comparison…</Empty>;const rep=r.report,active=["running","queued","cancelling"].includes(r.status),attempt=rep.attempts[idx<0?rep.attempts.length-1:idx];
 async function review(){B(true);try{R(await api("runs/"+id+"/reviews",{disposition:choice,reason}));Y("")}catch(e:any){onError(e.message)}finally{B(false)}}
 return <><button className="back" onClick={()=>go("/project/"+r.project)}>Repository</button><h1>Migration comparison</h1><p className="subtitle"><code>{id.slice(0,12)}</code> · {rep.provider} · {rep.phase}{!active&&<> · Run verdict <Badge value={rep.verdict}/></>}</p><Summary report={rep} attempt={attempt} active={active} id={id} status={r.status}/>
 {rep.error&&<p className="alert">{rep.error}</p>}{active&&<button onClick={()=>api("runs/"+id+"/cancel",{}).catch(e=>onError(e.message))}>Cancel run</button>}
 {attempt&&<><div className="sectionhead"><h2>Attempt timeline</h2><small>{rep.workflow.cases.length} fixture cases</small></div><div className="timeline" aria-label="Candidate attempt">{rep.attempts.map((a:Obj,i:number)=><button aria-pressed={a===attempt} key={a.number} onClick={()=>I(i)}><small>Attempt {a.number}</small><span>{a.origin==="recipe"?"Recipe repair":a.origin==="model"?"Model repair":i===0?"Migration":"Revised candidate"}</span><Badge value={a.verdict}/></button>)}</div>
 <Observations report={rep} attempt={attempt}/><CodeDiff key={"diff"+attempt.number} attempt={attempt} entry={rep.workflow.entry}/><Waves report={rep}/>
 <details className="panel"><summary>Raw observations and differences</summary><pre>{j({baseline:rep.baseline,candidate:attempt.observations,changes:attempt.changes,cases:attempt.cases,model:attempt.model})}</pre></details></>}
 <details className="panel"><summary>Evidence manifest</summary><pre>{j({policy:rep.policy,source:rep.snapshot,fixture:rep.fixture,baseline:rep.baseline_digest,images:rep.images,instability:rep.instability})}</pre></details>
 {!active&&<Delivery id={id} report={rep} status={r.status} api={api} onError={onError} onUpdate={R}/>}
 {!active&&<section className="panel"><h2>Reviewer decision</h2>{r.reviews.map((x:Obj)=><p key={x.id}><strong>{x.disposition}</strong> · {x.reason}</p>)}<label>Disposition<select value={choice} onChange={e=>C(e.target.value)}>{["investigate","intentional change","preserve"].map(x=><option key={x}>{x}</option>)}</select></label><label>Rationale<input value={reason} onChange={e=>Y(e.target.value)} placeholder="Why is this behavior acceptable or unresolved?"/></label><button disabled={!reason.trim()||busy} onClick={review}>Record decision</button></section>}</>
}
createRoot(document.getElementById("root")!).render(<App/>);
