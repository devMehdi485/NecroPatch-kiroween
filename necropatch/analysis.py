"""Read-only Tree-sitter inventory and explicit dependency advisory coverage."""
import importlib
import json
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from pathlib import PurePosixPath
from urllib.request import Request, urlopen
from tree_sitter import Language, Parser

@dataclass(frozen=True)
class AnalysisProvider:
    language: str
    extensions: tuple
    def parser(self):
        return parser_for(self.language)

ANALYZERS = [AnalysisProvider(lang,extensions) for lang,extensions in [
    ("javascript",(".js",".jsx",".cjs",".mjs")),("java",(".java",)),
    ("python",(".py",)),("php",(".php",)),("ruby",(".rb",)),("c_sharp",(".cs",))]]
EXT = {ext:provider.language for provider in ANALYZERS for ext in provider.extensions}
DEFS={"function_definition","function_declaration","method_declaration","method","singleton_method","class_definition","class_declaration","class","interface_declaration","local_function_statement","method_definition"}
IMPORTS={"import_statement","import_from_statement","import_declaration","using_directive","include_expression","require_expression","require_once_expression","include_once_expression"}
NAMES={"identifier","name","constant","type_identifier","property_identifier"}
RULES={"if_statement","if","unless","conditional_expression","case_statement","when"}
def parser_for(lang):
    module=importlib.import_module("tree_sitter_"+lang)
    return Parser(Language(module.language_php() if lang=="php" else module.language()))

def packages(files):
    items=set()
    gaps=[]
    for path,body in files.items():
        name=PurePosixPath(path).name.lower()
        try:
            if name=="package-lock.json":
                doc=json.loads(body)
                packages_map=doc.get("packages")
                if not isinstance(packages_map,dict):
                    gaps.append(path+" requires a packages map"); continue
                for loc,pkg in packages_map.items():
                    if loc and "node_modules/" in loc and pkg.get("version"):
                        items.add(("npm",pkg.get("name") or loc.split("node_modules/")[-1],pkg["version"],path))
            elif name=="composer.lock":
                doc=json.loads(body)
                for pkg in doc.get("packages",[])+doc.get("packages-dev",[]):
                    items.add(("Packagist",pkg["name"],pkg["version"].lstrip("v"),path))
            elif name.startswith("requirements") and name.endswith(".txt"):
                for spec in body.splitlines():
                    spec=spec.split("#")[0].strip()
                    if not spec:continue
                    m=re.fullmatch(r"([\w.-]+)==([\w.+-]+)",spec)
                    if m: items.add(("PyPI",m[1],m[2],path))
                    else:gaps.append(path+" unresolved: "+spec[:100])
            elif name=="gemfile.lock":
                for pkg,ver in re.findall(r"^    ([\w.-]+) \(([\w.-]+)\)$",body,re.M):
                    items.add(("RubyGems",pkg,ver,path))
            elif name=="packages.lock.json":
                for framework in json.loads(body).get("dependencies",{}).values():
                    for pkg,info in framework.items():
                        if "resolved" in info: items.add(("NuGet",pkg,info["resolved"],path))
            elif name=="gradle.lockfile":
                for group,mod,ver in re.findall(r"^([^:#\s]+):([^:\s]+):([^=\s]+)=",body,re.M):
                    items.add(("Maven",group+":"+mod,ver,path))
            elif name in {"pom.xml","package.json","composer.json","gemfile","pyproject.toml","build.gradle","yarn.lock","pnpm-lock.yaml"} or name.endswith(".csproj"):
                gaps.append(path+" declarations require a supported, resolved lockfile")
        except (ValueError,KeyError,TypeError,AttributeError):gaps.append("Malformed dependency manifest: "+path)
    return [dict(ecosystem=e,name=n,version=v,file=p) for e,n,v,p in sorted(items)],gaps

def advisories(items):
    if not items:return {"status":"no resolved packages","findings":[]}
    findings=[]
    aliases={}
    try:
        for i in range(0,len(items),100):
            group=items[i:i+100]
            queries=[{"package":{"name":p["name"],"ecosystem":p["ecosystem"]},"version":p["version"]} for p in group]
            req=Request("https://api.osv.dev/v1/querybatch",data=json.dumps({"queries":queries}).encode(),headers={"Content-Type":"application/json"})
            with urlopen(req,timeout=8) as res: results=json.load(res)["results"]
            if len(results)!=len(group):raise ValueError("Incomplete OSV response")
            for p,result in zip(group,results):
                for vuln in result.get("vulns",[]):
                    vid=vuln["id"]
                    finding={**p,"id":vid,"url":"https://osv.dev/vulnerability/"+quote(vid,safe="")}
                    findings.append(finding)
                    if vid not in aliases and len(aliases)<25:
                        with urlopen("https://api.osv.dev/v1/vulns/"+quote(vid,safe=""),timeout=6) as detail:
                            aliases[vid]=[a for a in json.load(detail).get("aliases",[]) if a.startswith("CVE-")]
                    finding["cves"]=aliases.get(vid,[])
        return {"status":"checked","findings":findings}
    except Exception as e:return {"status":"lookup incomplete","detail":str(e)[:240],"findings":findings}

def scan(files,check_osv=False):
    nodes=[]; edges=[]; rules=[]; symbols=[]; identifiers={}; filenames=set(files);calls=[]
    parsers={}
    for path,body in files.items():
        lang=EXT.get(PurePosixPath(path).suffix.lower())
        item={"path":path,"language":lang or "other","status":"inventory only","lines":len(body.splitlines())}
        nodes.append(item)
        if not lang: continue
        if lang not in parsers: parsers[lang]=next(p for p in ANALYZERS if p.language==lang).parser()
        raw=body.encode()
        root=parsers[lang].parse(raw).root_node
        item["status"]="partial parse" if root.has_error else "parsed"
        stack=[root]
        while stack:
            n=stack.pop()
            typ=n.type
            def excerpt(x):return raw[x.start_byte:x.end_byte][:320].decode(errors="replace")
            if typ in NAMES and n.child_count==0:
                word=excerpt(n);identifiers[word]=identifiers.get(word,0)+1
            if typ in DEFS:
                name=n.child_by_field_name("name")
                if name:symbols.append({"name":excerpt(name),"path":path,"line":n.start_point.row+1})
            if typ in {"call","call_expression","function_call_expression","method_invocation","invocation_expression"}:
                callee=n.child_by_field_name("function") or n.child_by_field_name("name") or n.child_by_field_name("method")
                if callee and callee.type in NAMES:
                    calls.append((path,n.start_point.row+1,excerpt(callee)))
            if typ in RULES:
                cond=n.child_by_field_name("condition") or n.child_by_field_name("test")
                rules.append({"path":path,"line":n.start_point.row+1,"predicate":excerpt(cond or n).splitlines()[0],"status":"candidate"})
            if typ in IMPORTS or (typ in {"call","call_expression"} and re.match(r"(?:require|require_relative)\b",excerpt(n))):
                statement=excerpt(n)
                quoted=re.findall(r"""['"]([^'"]+)['"]""",statement)
                mod=re.search(r"(?:from|import|using)\s+([\w.]+)",statement)
                ref=quoted[-1] if quoted else mod[1] if mod else statement
                base=posixpath.dirname(path)
                stem=ref.replace(".","/") if not quoted else ref
                candidates=[stem,posixpath.normpath(posixpath.join(base,stem))]
                found={p for prefix in candidates for ext in ("",*EXT) for p in (prefix+ext,prefix+"/index"+ext,prefix+"/__init__"+ext) if p in filenames}
                edges.append({"source":path,"target":next(iter(found)) if len(found)==1 else ref,"line":n.start_point.row+1,"confidence":"resolved" if len(found)==1 else "possible" if found else "unresolved"})
            stack.extend(reversed(n.named_children))
    targets={}
    for symbol in symbols:targets.setdefault(symbol["name"],set()).add(symbol["path"])
    for origin,line,callee in calls:
        for target in sorted(targets.get(callee,())):
            if target!=origin:
                edges.append({"source":origin,"target":target,"line":line,"symbol":callee,"confidence":"possible"})
    deps,gaps=packages(files)
    return {"files":nodes,"edges":edges,"rules":rules,"symbols":symbols,"dead_candidates":[s for s in symbols if identifiers.get(s["name"],0)<=1],"packages":deps,"coverage_gaps":gaps,"advisories":advisories(deps) if check_osv else {"status":"not requested","findings":[]}}
