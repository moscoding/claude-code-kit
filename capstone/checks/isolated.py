"""Исполняется как отдельная программа из check_capstone.py в новой копии проекта."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


def snapshot(root):
    entries = {}
    for folder, dirs, names in os.walk(root, onerror=lambda e: sys.exit(15)):
        for name in dirs + names:
            path = Path(folder, name)
            info = path.lstat()
            key = path.relative_to(root).as_posix()
            if stat.S_ISDIR(info.st_mode):
                entries[key] = ("dir", info.st_mode)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 4194304:
                entries[key] = (hashlib.sha256(path.read_bytes()).digest(), info.st_mode, info.st_mtime_ns)
            else:
                sys.exit(15)
    return entries


def main():
    job = json.loads(sys.stdin.buffer.read())
    with tempfile.TemporaryDirectory(dir=".") as home:
        root = Path(home).resolve() / "project"
        root.mkdir()
        for name, value in job["files"].items():
            if Path(name).is_absolute() or ".." in Path(name).parts:
                sys.exit(13)
            file = root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(base64.b64decode(value))
        env = dict(os.environ, HOME=str(root.parent), USERPROFILE=str(root.parent),
                   TMPDIR=str(root.parent), TEMP=str(root.parent), TMP=str(root.parent),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        before = snapshot(root)
        try:
            with tempfile.TemporaryFile() as log:
                res = subprocess.run([sys.executable, "-B", *job["args"]], cwd=root,
                                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                     env=env, timeout=20)
                log.seek(0)
                data = log.read(65537)
        except subprocess.TimeoutExpired:
            sys.exit(12)
        clean = root.is_dir() and not root.is_symlink() and before == snapshot(root)
        if len(data) > 65536:
            sys.exit(14)
        print(json.dumps([res.returncode, data.decode("utf-8", "replace"), clean]))


if __name__ == "__main__":
    main()
