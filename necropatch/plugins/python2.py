import ast
from necropatch.analysis import parser_for
from necropatch.providers import RuntimeProvider

class PythonProvider(RuntimeProvider):
    demo = True
    def migrate(self,files,cfg):
        result=dict(files);parser=parser_for("python")
        for path,source in files.items():
            if not path.endswith(".py"): continue
            raw=source.encode();stack=[parser.parse(raw).root_node];edits=[]
            while stack:
                n=stack.pop()
                if n.type=="print_statement":
                    text=raw[n.start_byte:n.end_byte]
                    args=text[5:].strip()
                    if not args.startswith(b">>") and not args.endswith(b","):edits.append((n.start_byte,n.end_byte,b"print("+args+b")"))
                elif n.type=="identifier" and raw[n.start_byte:n.end_byte]==b"xrange":edits.append((n.start_byte,n.end_byte,b"range"))
                stack.extend(n.named_children)
            for a,b,v in sorted(edits,reverse=True):raw=raw[:a]+v+raw[b:]
            result[path]=raw.decode()
        return result
    def repair(self,files,cfg,diff):
        result=dict(files)
        for path,src in files.items():
            if not path.endswith(".py"):continue
            try:tree=ast.parse(src)
            except SyntaxError:continue
            if any(isinstance(n,ast.ImportFrom) and n.module=="__future__" and any(a.name=="division" for a in n.names) for n in tree.body):continue
            class Division(ast.NodeTransformer):
                def visit_BinOp(self,node):
                    self.generic_visit(node)
                    if isinstance(node.op,ast.Div):
                        return ast.copy_location(ast.Call(func=ast.Name(id="_np_classic_div",ctx=ast.Load()),args=[node.left,node.right],keywords=[]),node)
                    return node
            if "_np_classic_div" in src or not any(isinstance(n,ast.Div) for n in ast.walk(tree)):continue
            Division().visit(tree)
            helper=ast.parse("def _np_classic_div(a, b):\n    return a // b if isinstance(a, int) and isinstance(b, int) else a / b").body[0]
            i=0
            while i<len(tree.body) and (isinstance(tree.body[i],ast.Expr) and isinstance(tree.body[i].value,ast.Constant) or isinstance(tree.body[i],ast.ImportFrom) and tree.body[i].module=="__future__"): i+=1
            tree.body.insert(i,helper);result[path]=ast.unparse(tree)+"\n"
        return result if result!=files else None

PROVIDER=PythonProvider("python2","Python scripts and APIs","Python 2.7","Python 3.13",("python:2.7.18-slim-buster","python:3.13.9-slim"),"script.py","python ../observer.py","allocation")
