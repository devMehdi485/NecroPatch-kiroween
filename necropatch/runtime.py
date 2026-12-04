import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import uuid
from . import ROOT

class Unavailable(RuntimeError):
    pass

def docker(*args, timeout=12):
    return subprocess.run(["docker",*args],capture_output=True,text=True,timeout=timeout,encoding="utf-8",errors="replace")

def image_id(tag):
    try:
        p=docker("image","inspect","--format","{{.Id}}",tag)
    except (OSError,subprocess.SubprocessError) as e:
        raise Unavailable(str(e)) from e
    if p.returncode:raise Unavailable("Docker cannot access "+tag+". "+p.stderr.strip()[-340:])
    return p.stdout.strip()

def execute(image, invocation, harness, files, config, stop):
    """Feed a bounded tar on stdin. Workloads receive no host mounts or credentials."""
    name="necropatch-"+uuid.uuid4().hex
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w") as archive:
        entries={"src/"+p:s.encode() for p,s in files.items()}
        entries["fixture.json"]=json.dumps(config,allow_nan=False).encode()
        entries["observer"+Path(harness).suffix]=(ROOT/"workers"/harness).read_bytes()
        for path,data in entries.items():
            item=tarfile.TarInfo(path);item.size=len(data);item.mode=0o644
            archive.addfile(item,io.BytesIO(data))
    from .public import docker_runtime
    isolation=["--runtime",docker_runtime()] if docker_runtime() else []
    cmd=["docker","run","--pull=never","--rm","-i","--init",*isolation,"--name",name,"--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--user","65534:65534","--memory","768m","--cpus","1.5","--pids-limit","150","--shm-size","128m","--tmpfs","/tmp:rw,nosuid,nodev,size=96m,mode=1777","--tmpfs","/work:rw,nosuid,nodev,size=96m,mode=1777","-e","HOME=/tmp","-e","TZ=UTC","-w","/work",image,"sh","-ec","tar xf - && cd src && "+invocation]
    if stop.is_set():raise Unavailable("Cancelled")
    with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        inp.write(buf.getvalue());inp.seek(0)
        # Docker startup and image unpacking count toward this wall-clock budget.
        timeout = max(1, min(600, int(os.environ.get("NECROPATCH_WORKER_TIMEOUT", "180"))))
        proc=subprocess.Popen(cmd,stdin=inp,stdout=out,stderr=err)
        deadline=time.monotonic()+timeout
        try:
            while proc.poll() is None:
                if stop.wait(.12):raise Unavailable("Cancelled")
                if time.monotonic()>deadline:raise Unavailable(f"Worker exceeded {timeout} seconds")
                if os.fstat(out.fileno()).st_size+os.fstat(err.fileno()).st_size>2_000_000:raise Unavailable("Worker output limit exceeded")
        finally:
            if proc.poll() is None:
                reason = sys.exception()
                proc.kill();proc.wait()
                try:
                    docker("rm","-f",name)
                except (OSError, subprocess.SubprocessError) as cleanup_error:
                    raise Unavailable(f"{reason or 'Worker stopped'}. Docker could not confirm cleanup of {name}") from cleanup_error
        out.seek(0);err.seek(0)
        if proc.returncode:raise Unavailable(err.read(4000).decode(errors="replace")[-1500:] or "Worker failed")
        try:
            data=json.loads(out.read(2_000_000))
        except (ValueError,UnicodeError) as e:raise Unavailable("Worker returned incomplete observations") from e
        if not isinstance(data,list) or len(data)!=len(config["cases"]):raise Unavailable("Missing observations")
        for obs,case in zip(data,config["cases"]):
            if not isinstance(obs,dict) or obs.get("case")!=case["name"] or not obs.get("steps"):
                raise Unavailable("Missing case observations")
        return data
