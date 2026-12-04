from necropatch.analysis import parser_for
from necropatch.providers import RuntimeProvider


class RubyProvider(RuntimeProvider):
    def validate(self, files, cfg):
        super().validate(files, cfg)
        if cfg.get("mode", "cli") != "cli" or cfg.get("database") or cfg.get("table"):
            raise ValueError("The Ruby adapter supports JSON stdin/stdout workflows")

    def migrate(self, files, cfg):
        migrated = dict(files)
        parser = parser_for("ruby")
        for path, source in files.items():
            if not path.endswith(".rb"):
                continue
            raw = source.encode()
            pending = [parser.parse(raw).root_node]
            edits = []
            while pending:
                node = pending.pop()
                if node.type == "call":
                    receiver = node.child_by_field_name("receiver")
                    method = node.child_by_field_name("method")
                    if (receiver and receiver.type == "constant" and receiver.text in (b"File", b"Dir")
                            and method and method.text == b"exists?"):
                        edits.append((method.start_byte, method.end_byte))
                pending.extend(node.named_children)
            for start, end in sorted(edits, reverse=True):
                raw = raw[:start] + b"exist?" + raw[end:]
            migrated[path] = raw.decode()
        return migrated


PROVIDER = RubyProvider("ruby2", "Ruby release checks", "Ruby 2.7", "Ruby 3.3",
                        ("ruby:2.7.8-slim", "ruby:3.3.8-slim"), "script.rb",
                        "ruby ../observer.rb", "release")
