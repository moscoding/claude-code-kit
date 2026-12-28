"""Две проверки собственных учебных скриптов в пустых рабочих копиях.
Только --docker изолирует выполнение от остального проекта и внешней сети.
"""
import base64
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid

IMAGE = "python:3.12-slim"
MAX_FILE = 4 * 1024 * 1024
MODES = {"--docker", "--local"}


class ReplayError(Exception):
    """Сообщение без содержимого документов и переменных окружения."""


def mode():
    selected = MODES.intersection(sys.argv[1:])
    if len(selected) != 1:
        raise ReplayError("После чтения скрипта добавьте --docker (нужен образ python:3.12-slim) "
                          "или --local для своего проверенного кода. Без выбора код не запускается.")
    return next(iter(selected))


def checked_bytes(root, name):
    """Читаем только обычные файлы в папке упражнения, без переходов по ссылкам."""
    p = Path(root)
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts:
        raise ReplayError("Путь к файлу выходит из рабочей копии.")
    for part in rel.parts:
        p = p / part
        if p.is_symlink():
            raise ReplayError(f"Вместо ссылки на {name} нужна обычная копия файла.")
    if not p.is_file():
        raise ReplayError(f"Нет файла {name}.")
    if p.stat().st_size > MAX_FILE:
        raise ReplayError(f"Для учебного файла {name} действует предел 4 МиБ.")
    return p.read_bytes()


# В контейнер не монтируются каталоги с компьютера. Пакет с входными файлами
# идёт через stdin. Назад получаем только указанный результат.
_RUNNER = r'''
import base64, json, os, pathlib, stat, subprocess, sys
P = pathlib.Path
spec = json.loads(sys.stdin.buffer.read())
for name in ("inputs", "scripts", "outputs", "work"):
    P(name).mkdir()
files = {k: base64.b64decode(v) for k,v in spec["files"].items()}
for k,v in files.items():
    P(k).write_bytes(v)
try:
    proc = subprocess.run([sys.executable, "-IB", spec["script"]], stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
except subprocess.TimeoutExpired:
    sys.exit(12)
if proc.returncode:
    sys.exit(13)
def ordinary(path):
    if any(p.is_symlink() for p in path.parents) or not path.exists():
        return False
    s = path.lstat()
    return stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and 0 <= s.st_size <= 4194304
for k,v in files.items():
    if not ordinary(P(k)) or P(k).read_bytes() != v:
        sys.exit(14)
out = P(spec["result"])
tree = {x.as_posix() for x in P(".").rglob("*")}
if not ordinary(out) or not out.stat().st_size:
    sys.exit(15)
if tree != set(files) | {str(out), "inputs", "scripts", "outputs", "work"}:
    sys.exit(16)
sys.stdout.buffer.write(out.read_bytes())
'''


def replay(project, script, inputs, result):
    chosen = mode()
    files = {script: checked_bytes(project, script), **inputs}
    if not files[script].strip():
        raise ReplayError(f"Пустой {script}. Нужна повторная сборка из исходных данных.")
    if any(len(v) > MAX_FILE for v in files.values()):
        raise ReplayError("Один из учебных файлов превышает 4 МиБ.")
    data = json.dumps({"files": {p: base64.b64encode(b).decode("ascii") for p,b in files.items()},
                       "script": script, "result": result}).encode()
    errors = {
        12: "Расчёт не завершился за 20 секунд.",
        13: f"{script} завершился с ошибкой. Проверьте запуск без готовых файлов в outputs/.",
        14: "Скрипт изменил или удалил входной файл либо свой код.",
        15: f"Скрипт не создал непустой {result} в чистой копии.",
        16: f"В чистой копии появился посторонний файл. Записывайте только {result}.",
    }
    return run_copy(chosen, _RUNNER, data, errors, result)


def run_copy(chosen, runner, data, errors, result):
    if chosen not in MODES:
        raise ReplayError("Перед запуском выберите --docker или --local.")
    name = "claude-kit-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="kit-check-") as tmp:
        if chosen == "--docker":
            docker = shutil.which("docker")
            if not docker:
                raise ReplayError("Не найден Docker. Установите его для запуска с изоляцией.")
            cmd = [docker, "run", "--rm", "-i", "--name", name, "--pull=never", "--network=none",
                   "--read-only", "--security-opt=no-new-privileges", "--cap-drop=ALL",
                   "--user=65534:65534", "--pids-limit=32", "--memory=256m", "--cpus=1",
                   "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777", "--workdir=/tmp",
                   IMAGE, "python", "-IBc", runner]
            env = None
        else:
            # --local: отдельная папка защищает от случайного использования старого
            # результата. Она не ограничивает права учётной записи.
            cmd = [sys.executable, "-IBc", runner]
            env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
            env.update(HOME=tmp, USERPROFILE=tmp, TEMP=tmp, TMPDIR=tmp, TMP=tmp,
                       PATH=os.path.dirname(sys.executable) + os.pathsep + os.defpath)
        with tempfile.TemporaryFile() as output:
            try:
                run = subprocess.run(cmd, input=data, cwd=tmp, env=env, stdout=output,
                                     stderr=subprocess.DEVNULL, timeout=40)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                if chosen == "--docker":
                    try:
                        subprocess.run([docker, "rm", "-f", name], timeout=10,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if isinstance(exc, KeyboardInterrupt):
                    raise
                raise ReplayError("Время повторной проверки истекло.") from exc
            if run.returncode:
                raise ReplayError(errors.get(run.returncode,
                    "Проверьте доступность Docker и локального образа python:3.12-slim."
                    if chosen == "--docker" else "Ошибка запуска Python в чистой копии."))
            output.seek(0)
            value = output.read(MAX_FILE + 1)
            if not value or len(value) > MAX_FILE:
                raise ReplayError(f"Проверьте размер {result}, допустимо до 4 МиБ.")
            return value
