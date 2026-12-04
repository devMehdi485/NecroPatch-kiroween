from necropatch import ROOT
from necropatch.providers import RuntimeProvider
from necropatch.runtime import execute

class ServiceProvider(RuntimeProvider):
    architecture = "service"

    def __init__(self, original, executable):
        super().__init__(original.id + "-service", original.label + " as a service",
                         original.legacy, "FastAPI + OpenAPI",
                         (original.images[0], "necropatch-fastapi:1"), original.harness,
                         original.invocation, original.example)
        self.original = original
        self.executable = executable

    def validate(self, files, cfg):
        super().validate(files, cfg)
        if cfg.get("mode", "cli") != "cli":
            raise ValueError("Architectural migration expects a JSON stdin/stdout script")
        for path in ("necropatch_gateway.py", "service-requirements.txt"):
            if path in files:
                raise ValueError("Reserved service output already exists: " + path)

    def migrate(self, files, cfg):
        migrated = self.original.migrate(files, cfg)
        folder = ROOT / "workers" / "fastapi"
        gateway = (folder / "gateway.py.in").read_text(encoding="utf8")
        command = [self.executable, "-f", cfg["entry"]] if self.executable == "php" else [self.executable, "--", cfg["entry"]]
        migrated["necropatch_gateway.py"] = gateway.replace("subprocess.run(COMMAND,", "subprocess.run(" + repr(command) + ",")
        migrated["service-requirements.txt"] = (folder / "requirements.txt").read_text(encoding="utf8")
        return migrated

    def repair(self, files, cfg, diff):
        return self.original.repair(files, cfg, diff)

    def observe(self, image, files, cfg, target, stop):
        if not target:
            return self.original.observe(image, files, cfg, False, stop)
        return execute(image, "python3.13 ../observer.py", "service_http.py", files,
                       {**cfg, "ledger_observer": self.original.harness}, stop)
