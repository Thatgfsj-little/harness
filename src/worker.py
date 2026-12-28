import json, os, resource, subprocess, sys, tempfile
from pathlib import Path

LIMIT = 2 * 1024 * 1024

def target(args):
    p = Path(args["path"]).resolve()
    if not p.is_relative_to("/work"):
        raise ValueError("outside workspace")
    return p

def read(args):
    p = target(args)
    if p.is_dir():
        return "\n".join(sorted(f.name + ("/" if f.is_dir() else "") for f in p.iterdir()))
    if not p.is_file() or p.stat().st_size > LIMIT:
        raise ValueError("expected regular file <= 2 MiB; use exec for larger files")
    with p.open(encoding="utf8", newline="") as f:
        return f.read(LIMIT)

def edit(args):
    p = target(args)
    text = args["text"]
    before = p.stat() if p.exists() else None
    if "old" in args:
        old, source = args["old"], read(args)
        if not old or source.find(old) < 0 or source.find(old) != source.rfind(old):
            raise ValueError("old must have one unique match")
        text = source.replace(old, text, 1)
    elif before is not None:
        raise ValueError("already exists; supply old for replacement")
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode())
            if before:
                os.fchmod(fd, before.st_mode & 0o777)
        if before:
            now = p.stat()
            if (before.st_ino, before.st_mtime_ns, before.st_size) != (now.st_ino, now.st_mtime_ns, now.st_size):
                raise ValueError("file changed; read again")
            os.replace(tmp, p)
        else:
            os.link(tmp, p)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return "saved"

def execute(args):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.run(["/bin/sh", "-c", args["command"]], stdin=subprocess.DEVNULL,
                              stdout=out, stderr=err, timeout=45)
        parts = [f"exit={proc.returncode}"]
        for label, stream in (("stdout", out), ("stderr", err)):
            stream.seek(0)
            data = stream.read(LIMIT + 1)
            if data:
                parts.extend([label, data[:LIMIT].decode(errors="replace")])
            if len(data) > LIMIT:
                parts.append("[output exceeds 2 MiB; truncated]")
        return "\n".join(parts)

try:
    resource.setrlimit(resource.RLIMIT_AS, (2048 << 20, 2048 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))
    name, args = json.load(sys.stdin)
    print({"edit": edit, "read": read, "exec": execute}[name](args), end="")
except Exception as exc:
    print("error:", str(exc))
    sys.exit(1)
