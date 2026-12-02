import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import PurePosixPath
from urllib.request import urlopen

LIMIT = 16 * 1024 * 1024
IGNORE = {".git", ".svn", "node_modules", ".venv", ".deps", "__pycache__", ".necropatch"}
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1,10)), *(f"lpt{i}" for i in range(1,10))}

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def safe_path(value):
    if not isinstance(value, str) or len(value)>400 or "\\" in value:
        raise ValueError("Invalid source path")
    parts = value.split("/")
    if any(not p or p in {".",".."} or p.endswith((".", " ")) or re.search(r'[\x00-\x1f:<>|"?*]', p) or p.split(".")[0].lower() in RESERVED for p in parts):
        raise ValueError("Invalid source path: " + value[:80])
    return value

def ignored(path):
    return any(p.lower() in IGNORE or p.lower().startswith(".env") for p in path.split("/"))

def snapshot(files):
    if not isinstance(files, dict) or len(files)>3000:
        raise ValueError("Maximum 3000 source files")
    total = 0
    result = {}
    seen = set()
    for name, value in files.items():
        safe_path(name)
        if ignored(name):
            continue
        if not isinstance(value,str):
            raise ValueError("Source must be text")
        total += len(value.encode())
        if total>LIMIT or len(value.encode())>1024*1024:
            raise ValueError("Source exceeds 16 MiB total or 1 MiB per file")
        if name.casefold() in seen:
            raise ValueError("Case-colliding source paths")
        seen.add(name.casefold())
        result[name]=value
    if not result:
        raise ValueError("No readable source files")
    if any(str(p).casefold() in seen for name in result for p in PurePosixPath(name).parents):
        raise ValueError("File/directory path collision")
    return result

def unzip(data, strip_root=False):
    if len(data)>LIMIT:
        raise ValueError("Archive exceeds 16 MiB")
    files,skipped={},[]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        items=z.infolist()
        if len(items)>4000 or sum(f.file_size for f in items)>LIMIT:
            raise ValueError("Expanded archive exceeds limits")
        for f in items:
            if f.is_dir(): continue
            name=safe_path(f.filename)
            if strip_root: name=name.partition("/")[2]
            if not name or ignored(name): continue
            if name in files: raise ValueError("Duplicate archive path")
            if stat.S_ISLNK(f.external_attr>>16) or f.file_size>1024*1024:
                skipped.append(name); continue
            raw=z.read(f)
            try:
                if b"\x00" in raw: raise ValueError()
                files[name]=raw.decode("utf-8-sig")
            except (ValueError,UnicodeError):
                skipped.append(name)
    return snapshot(files),skipped

def github(repo,commit):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+",repo) or not re.fullmatch(r"[0-9a-fA-F]{40}",commit) or ".." in repo:
        raise ValueError("Supply owner/repository and a full GitHub commit SHA")
    with urlopen(f"https://codeload.github.com/{repo}/zip/{commit}",timeout=20) as response:
        return unzip(response.read(LIMIT+1),True)
