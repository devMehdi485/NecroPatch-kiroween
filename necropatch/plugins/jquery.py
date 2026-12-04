import re
from necropatch.providers import RuntimeProvider
from necropatch.analysis import parser_for

class BrowserProvider(RuntimeProvider):
    demo = True
    def migrate(self,files,cfg):
        result=dict(files)
        for path,src in files.items():
            if not path.endswith(".js") or path.startswith("vendor/") or path.endswith(".min.js"):continue
            ts=path[:-3]+".ts"
            if ts in files:raise ValueError("TypeScript destination already exists: "+ts)
            raw=src.encode();nodes=[parser_for("javascript").parse(raw).root_node];edits=[]
            while nodes:
                n=nodes.pop()
                if n.type=="member_expression":
                    prop=n.child_by_field_name("property")
                    receiver=n.child_by_field_name("object")
                    factory=receiver.child_by_field_name("function") if receiver and receiver.type=="call_expression" else None
                    if factory and prop and raw[factory.start_byte:factory.end_byte] in (b"$",b"jQuery"):
                        rename={b"bind":b"on",b"unbind":b"off"}.get(raw[prop.start_byte:prop.end_byte])
                        if rename:edits.append((prop.start_byte,prop.end_byte,rename))
                nodes.extend(n.named_children)
            for a,b,v in sorted(edits,reverse=True):raw=raw[:a]+v+raw[b:]
            result.pop(path);result[ts]=raw.decode()
        result.setdefault("necropatch-globals.d.ts","declare var $: any;\ndeclare var jQuery: any;\n")
        return result

PROVIDER=BrowserProvider("jquery","Browser journeys","Legacy jQuery","TypeScript",("necropatch-browser:1.58.2","necropatch-browser:1.58.2"),"browser.cjs","node ../observer.cjs","checkout",True)
