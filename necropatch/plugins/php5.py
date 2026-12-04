import re
from necropatch.analysis import parser_for
from necropatch.providers import RuntimeProvider

class PHPProvider(RuntimeProvider):
    demo = True
    def migrate(self,files,cfg):
        result=dict(files)
        for path,source in files.items():
            if not path.endswith(".php"):continue
            raw=source.encode(); stack=[parser_for("php").parse(raw).root_node]; edits=[]
            while stack:
                n=stack.pop()
                if n.type=="function_call_expression":
                    name=n.child_by_field_name("function")
                    if name and raw[name.start_byte:name.end_byte].lower()==b"sizeof":
                        edits.append((name.start_byte,name.end_byte,b"count"))
                stack.extend(n.named_children)
            for a,b,v in sorted(edits,reverse=True):raw=raw[:a]+v+raw[b:]
            result[path]=raw.decode()
        return result
    def repair(self,files,cfg,diff):
        result=dict(files)
        for path,src in files.items():
            if not path.endswith(".php"):continue
            raw=src.encode();nodes=[parser_for("php").parse(raw).root_node];edits=[]
            while nodes:
                n=nodes.pop()
                if n.type=="binary_expression":
                    expr=raw[n.start_byte:n.end_byte]
                    m=re.fullmatch(rb"(0\s*==\s*)(\$[a-zA-Z_]\w*)",expr)
                    if m:edits.append((n.start_byte,n.end_byte,m[1]+b"(float) "+m[2]))
                nodes.extend(n.named_children)
            for a,b,v in sorted(edits,reverse=True):raw=raw[:a]+v+raw[b:]
            result[path]=raw.decode()
        return result if result!=files else None

PROVIDER=PHPProvider("php5","PHP web and ledger","PHP 5.6","PHP 8.4",("php:5.6.40-cli","php:8.4.15-cli"),"script.php","php ../observer.php","invoice")
