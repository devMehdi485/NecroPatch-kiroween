import React,{useEffect,useRef,useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";

type Obj=Record<string,any>;
type Provider={id:string,label:string,legacy:string,target:string,example:string,browser:boolean,images:string[],template?:Obj};
const j=(v:any)=>JSON.stringify(v,null,2);
async function api(path:string,body?:any){
  const res=await fetch("/api/"+path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Necropatch":"workbench"},body:JSON.stringify(body)});
  const data=await res.json();if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:j(data));return data;
}
const icons:Record<string,string>={lab:"M3 16h4l3-11 4 15 3-10 2 6h3",folder:"M3 6h7l2 3h9v11H3z",grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",runs:"M3 12h4l3-7 4 14 3-7h4",add:"M12 4v16M4 12h16",branch:"M6 4v15M6 15c8 0 12-3 12-11",file:"M6 2h8l4 4v16H6z M14 2v5h4",code:"m8 7-5 5 5 5m8-10 5 5-5 5",play:"m7 4 13 8-13 8z",layers:"m2 8 10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5",check:"m3 12 6 6L21 5",box:"m2 7 10-5 10 5v10l-10 5-10-5z M2 7l10 5 10-5 M12 12v10"};
function Icon({name,size=18}:{name:string,size?:number}){return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]||icons.file}/></svg>}
function go(s:string){location.hash=s}
function useRoute(){const [r,set]=useState(location.hash.slice(1)||"/");useEffect(()=>{const f=()=>set(location.hash.slice(1)||"/");window.addEventListener("hashchange",f);return()=>window.removeEventListener("hashchange",f)},[]);return r.split("/").filter(Boolean)}
function Status({v}:{v:string}){return <span className={"status "+(v==="matched"||v==="complete"?"pass":v==="divergent"||v==="inconclusive"?"warn":"")}>{v}</span>}
function Empty({children}:{children:React.ReactNode}){return <div className="empty">{children}</div>}
function App(){
 const [providers,P]=useState<Provider[]>([]),[projects,U]=useState<Obj[]>([]),[runs,R]=useState<Obj[]>([]),[error,E]=useState(""),[modal,M]=useState(false),[busy,B]=useState(false);
 const [section,id]=useRoute();
 const refresh=async()=>{const [p,u,r]=await Promise.all([api("providers"),api("projects"),api("runs")]);P(p);U(u);R(r)};
 useEffect(()=>{refresh().catch(e=>E(e.message))},[section,id]);
 async function example(p:Provider){B(true);try{const proj=await api("specimens/"+p.id,{});await refresh();go("/project/"+proj.id)}catch(e:any){E(e.message)}finally{B(false)}}
 const navigate=(s:string)=>{E("");go(s)};
 return <div className="shell"><aside><a className="brand" href="#/"><span className="brandmark"><Icon name="lab" size={26}/></span>NecroPatch</a><small className="navlabel">WORKBENCH</small>
 {[["grid","Overview","/"],["folder","Repositories","/repositories"],["runs","Run history","/history"]].map(([icon,name,path])=><button key={name} className={"nav "+((!section&&path==="/")||(section==="project"&&path==="/repositories")||(section==="run"&&path==="/history")||("/"+section===path)?"active":"")} onClick={()=>navigate(path)}><Icon name={icon}/>{name}</button>)}
 <div className="local"><i/> Local workspace</div></aside>
 <main><header><span>Workspace <b>/</b> {section==="run"?"Comparison":section==="project"?"Repository":section==="history"?"Run history":section==="repositories"?"Repositories":"Overview"}</span><button className="primary" onClick={()=>M(true)}><Icon name="add"/> Import repository</button></header>
 {error&&<div role="alert" className="alert">{error}<button onClick={()=>E("")}>Dismiss</button></div>}
 <div className="content">
 {!section&&<><h1>Migration workbench</h1><p className="subtitle">Inspect legacy code, migrate a workflow, and compare its behavior.</p>
 <div className="metrics">{[[projects.length,"Repositories","folder"],[runs.length,"Verification runs","runs"],[providers.length,"Runtime adapters","layers"]].map(([num,label,icon])=><div className="metric" key={String(label)}><Icon name={String(icon)}/><strong>{num}</strong><span>{label}</span></div>)}</div>
 <h2>Runnable specimens</h2><div className="cards">{providers.map((p,i)=><article key={p.id} className={"specimen tone"+i}><div className="specicon"><Icon name={p.browser?"code":"branch"} size={28}/></div><small>{p.legacy} <span>→</span> {p.target}</small><h3>{p.example.charAt(0).toUpperCase()+p.example.slice(1)}</h3><p>{p.label}</p><button disabled={busy} onClick={()=>example(p)}><Icon name="folder"/> Open specimen</button></article>)}</div>
 <ProjectList rows={projects.slice(0,5)}/></>}
 {section==="repositories"&&<><h1>Repositories</h1><ProjectList rows={projects} title="Imported snapshots"/></>}
 {section==="history"&&<><h1>Run history</h1><Runs rows={runs} projects={projects}/></>}
 {section==="project"&&id&&<Project key={id} id={id} providers={providers} onError={e=>E(e)}/>}
 {section==="run"&&id&&<Run key={id} id={id} onError={e=>E(e)}/>}
 </div></main>{modal&&<Import onClose={()=>M(false)} onDone={async(p)=>{M(false);await refresh();go("/project/"+p.id)}}/>}</div>
}
function ProjectList({rows,title="Recent repositories"}:{rows:Obj[],title?:string}){return <section><h2>{title}</h2>{rows.length?<div className="list">{rows.map(p=><button key={p.id} onClick={()=>go("/project/"+p.id)}><Icon name="folder"/><strong>{p.name}</strong><span>{p.origin}</span><time>{new Date(p.created*1000).toLocaleDateString()}</time></button>)}</div>:<Empty>Import a repository or open a specimen to create your first snapshot.</Empty>}</section>}
function Runs({rows,projects=[]}:{rows:Obj[],projects?:Obj[]}){return rows.length?<div className="list">{rows.map(r=><button key={r.id} onClick={()=>go("/run/"+r.id)}><Icon name="runs"/><strong>{projects.find(p=>p.id===r.project)?.name||"Comparison"} <code>{r.id.slice(0,8)}</code></strong><Status v={r.status}/><time>{new Date(r.created*1000).toLocaleString()}</time></button>)}</div>:<Empty>No verification runs yet.</Empty>}
function Import({onClose,onDone}:{onClose:()=>void,onDone:(p:Obj)=>void}){
 const [kind,K]=useState("Folder"),[error,E]=useState(""),[busy,B]=useState(false),[repo,R]=useState(""),[sha,S]=useState("");const input=useRef<HTMLInputElement>(null);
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
 useEffect(()=>{let live=true;Promise.all([api("projects/"+id),api("runs?project="+id)]).then(([p,r])=>{if(!live)return;P(p);R(r);F(Object.keys(p.files)[0]);V(p.provider||"");C(j(p.workflow||{entry:Object.keys(p.files)[0],mode:"cli",cases:[{name:"Example",steps:[{}]}]}))}).catch(e=>onError(e.message));return()=>{live=false}},[id]);
 if(!p)return <Empty>Loading snapshot…</Empty>;const a=p.analysis;
 function source(f:string,l=0){F(f);L(l);T("Source")}
 async function run(){B(true);try{const v=await api("runs",{project:id,provider,workflow:JSON.parse(cfg),overrides:Object.keys(JSON.parse(over)).length?JSON.parse(over):null,allow_model:model});go("/run/"+v.id)}catch(e:any){onError(e.message)}finally{B(false)}}
 return <><small className="eyebrow">REPOSITORY SNAPSHOT</small><h1>{p.name}</h1><p className="subtitle">{a.files.length} files · {a.symbols.length} symbols · {a.rules.length} candidate rules</p>
 <div className="tabs">{["Analysis","Source","Verification","History"].map(x=><button className={tab===x?"sel":""} onClick={()=>T(x)} key={x}>{x}</button>)}</div>
 {tab==="Analysis"&&<><div className="sectionhead"><h2>Dependency graph</h2><span>{a.edges.length} references</span></div><Graph analysis={a} open={source}/>
 <div className="columns"><section className="panel"><h2>Business rules</h2>{a.rules.length?a.rules.slice(0,100).map((r:Obj,i:number)=><button className="finding" onClick={()=>source(r.path,r.line)} key={i}><code>{r.predicate}</code><small>{r.path} · line {r.line}</small></button>):<p>No branch predicates extracted.</p>}</section>
 <section className="panel"><h2>Dead-code candidates</h2><p className="hint">Names with no other occurrence in parsed files. Dynamic callers need review.</p>{a.dead_candidates.slice(0,50).map((s:Obj,i:number)=><button className="finding" key={i} onClick={()=>source(s.path,s.line)}>{s.name}<small>{s.path} · line {s.line}</small></button>)}</section></div>
 <section className="panel"><div className="sectionhead"><h2>Dependency advisories</h2><button disabled={busy} onClick={async()=>{B(true);try{await api("projects/"+id+"/advisories",{});P(await api("projects/"+id))}catch(e:any){onError(e.message)}finally{B(false)}}}>Check OSV</button></div><p>{a.packages.length} resolved packages · {a.advisories.status}</p>{a.advisories.detail&&<p>{a.advisories.detail}</p>}{a.advisories.findings.map((x:Obj,i:number)=><p key={i}><a href={x.url} target="_blank" rel="noreferrer">{x.id}</a> {(x.cves||[]).join(", ")} · {x.name} {x.version}</p>)}{a.coverage_gaps.map((x:string)=><p className="hint" key={x}>{x}</p>)}{a.skipped?.length>0&&<details><summary>Skipped files ({a.skipped.length})</summary><pre>{a.skipped.join("\n")}</pre></details>}</section></>}
 {tab==="Analysis"&&<RuleReview project={p} update={P} onError={onError}/>}
 {tab==="Source"&&<section className="panel"><label>File<select value={file} onChange={e=>{F(e.target.value);L(0)}}>{a.files.map((f:Obj)=><option key={f.path} value={f.path}>{f.path} · {f.status}</option>)}</select></label><div className="source">{(p.files[file]||"").split("\n").map((s:string,i:number)=><div className={i+1===line?"highlight":""} key={i}><b>{i+1}</b><code>{s||" "}</code></div>)}</div></section>}
 {tab==="Verification"&&<section className="panel"><h2>Verify a migration</h2><label>Runtime adapter<select value={provider} onChange={e=>{const key=e.target.value;V(key);const t=providers.find(v=>v.id===key)?.template;if(t&&!p.provider){const entry=Object.keys(p.files).find(x=>x.endsWith("."+t.entry.split(".").pop()))||t.entry;C(j({...t,entry}))}}}><option value="">Choose an adapter</option>{providers.map(v=><option key={v.id} value={v.id}>{v.legacy} → {v.target}</option>)}</select></label><label>Workflow and fixtures<textarea rows={13} spellCheck={false} value={cfg} onChange={e=>C(e.target.value)}/></label>
 <details><summary>Candidate file overrides</summary><p className="hint">Use a JSON object mapping repository paths to replacement content.</p><textarea aria-label="Candidate overrides" rows={5} value={over} onChange={e=>O(e.target.value)}/></details><label className="inline"><input type="checkbox" checked={model} onChange={e=>M(e.target.checked)}/> Allow the configured model to repair the entry file</label><button disabled={!provider||busy} className="primary" onClick={run}><Icon name="play"/> Run verification</button></section>}
 {tab==="History"&&<Runs rows={runs}/>}</>
}
function RuleReview({project,update,onError}:{project:Obj,update:(p:Obj)=>void,onError:(s:string)=>void}){
 const [idx,S]=useState(0),[meaning,M]=useState(""),[disposition,D]=useState("confirmed"),[busy,B]=useState(false);
 const rules=project.analysis.rules;if(!rules.length)return null;
 async function save(){B(true);try{update(await api("projects/"+project.id+"/rules",{...rules[idx],meaning,disposition}));M("")}catch(e:any){onError(e.message)}finally{B(false)}}
 return <details className="panel"><summary>Review a candidate business rule</summary><label>Source predicate<select value={idx} onChange={e=>S(Number(e.target.value))}>{rules.map((r:Obj,i:number)=><option value={i} key={i}>{r.path}:{r.line} · {r.predicate.slice(0,80)}</option>)}</select></label><label>Interpretation<input value={meaning} onChange={e=>M(e.target.value)}/></label><label>Decision<select value={disposition} onChange={e=>D(e.target.value)}><option>confirmed</option><option>corrected</option></select></label><button disabled={busy||!meaning.trim()} onClick={save}>Save interpretation</button>{project.rule_reviews?.map((r:Obj,i:number)=><p key={i}>{r.path}:{r.line} · {r.disposition} · {r.meaning}</p>)}</details>
}
function Graph({analysis:a,open}:{analysis:Obj,open:(f:string,l?:number)=>void}){
 const [search,S]=useState("");const edges=a.edges.filter((e:Obj)=>(e.source+e.target).toLowerCase().includes(search.toLowerCase()));
 return <section className="panel graph"><input aria-label="Filter graph" value={search} onChange={e=>S(e.target.value)} placeholder="Filter files and references"/>{edges.slice(0,80).map((e:Obj,i:number)=><div className="edge" key={i}><button onClick={()=>open(e.source,e.line)}>{e.source}</button><span className="wire">{e.confidence}</span>{e.confidence==="resolved"?<button onClick={()=>open(e.target)}>{e.target}</button>:<code>{e.target}</code>}</div>)}<div className="chips">{a.files.filter((f:Obj)=>f.path.toLowerCase().includes(search.toLowerCase())).slice(0,100).map((f:Obj)=><button key={f.path} onClick={()=>open(f.path)}><Icon name="file"/>{f.path}<small>{f.status}</small></button>)}</div>{edges.length>80&&<small>Showing the first 80 matching references.</small>}</section>
}
function Run({id,onError}:{id:string,onError:(s:string)=>void}){
 const [r,R]=useState<Obj>(),[idx,I]=useState(-1),[choice,C]=useState("investigate"),[reason,Y]=useState(""),[busy,B]=useState(false);
 useEffect(()=>{let live=true,t:number;async function poll(){try{const d=await api("runs/"+id);if(!live)return;R(d);if(["running","queued","cancelling"].includes(d.status))t=window.setTimeout(poll,800)}catch(e:any){if(live)onError(e.message)}}poll();return()=>{live=false;clearTimeout(t)}},[id]);
 if(!r)return <Empty>Loading comparison…</Empty>;const rep=r.report,active=["running","queued","cancelling"].includes(r.status),attempt=rep.attempts[idx<0?rep.attempts.length-1:idx];
 async function review(){B(true);try{R(await api("runs/"+id+"/reviews",{disposition:choice,reason}));Y("")}catch(e:any){onError(e.message)}finally{B(false)}}
 return <><button className="back" onClick={()=>go("/project/"+r.project)}>Repository</button><h1>Migration comparison</h1><p className="subtitle"><code>{id.slice(0,12)}</code> · {rep.provider} · {rep.phase}</p><div className="panel"><div className="sectionhead"><h2>Verification result</h2><Status v={active?r.status:rep.verdict}/></div>{rep.error&&<p className="alert">{rep.error}</p>}<p>{rep.workflow.cases.length} fixture cases · {rep.attempts.length} candidate attempts · {rep.policy}</p>{active?<button onClick={()=>api("runs/"+id+"/cancel",{}).catch(e=>onError(e.message))}>Cancel run</button>:<a className="button" href={"/api/runs/"+id+"/export"}>Export replay bundle</a>}</div>
 {attempt&&<section className="panel"><label>Candidate attempt<select value={idx<0?rep.attempts.length-1:idx} onChange={e=>I(Number(e.target.value))}>{rep.attempts.map((a:Obj,i:number)=><option value={i} key={i}>Attempt {i+1} · {a.verdict}</option>)}</select></label>{(attempt.cases||[]).map((c:Obj)=><p key={c.name}>{c.name} · {c.steps} steps <Status v={c.verdict}/></p>)}{(attempt.changes||[]).map((d:Obj,i:number)=><div className="diff" key={i}><code>{d.path}</code><div><pre>{j(d.before)}</pre><pre>{j(d.after)}</pre></div></div>)}<details><summary>Candidate patch</summary><pre>{attempt.patch||"Source unchanged"}</pre></details><details><summary>Raw observations</summary><div className="columns"><pre>{j(rep.baseline)}</pre><pre>{j(attempt.observations)}</pre></div></details></section>}
 <details className="panel"><summary>Evidence manifest</summary><pre>{j({source:rep.snapshot,fixture:rep.fixture,baseline:rep.baseline_digest,images:rep.images,instability:rep.instability})}</pre></details>
 {!active&&<section className="panel"><h2>Reviewer decision</h2>{r.reviews.map((x:Obj)=><p key={x.id}><strong>{x.disposition}</strong> · {x.reason}</p>)}<label>Disposition<select value={choice} onChange={e=>C(e.target.value)}>{["investigate","intentional change","preserve"].map(x=><option key={x}>{x}</option>)}</select></label><label>Rationale<input value={reason} onChange={e=>Y(e.target.value)} placeholder="Why is this behavior acceptable or unresolved?"/></label><button disabled={!reason.trim()||busy} onClick={review}>Record decision</button></section>}</>
}
createRoot(document.getElementById("root")!).render(<App/>);
