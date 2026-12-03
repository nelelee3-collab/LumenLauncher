from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from threading import RLock

import requests

VERSION = "0.1.1"
ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))
DATA = Path(os.environ.get("LUMEN_DATA", ROOT / "data")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
LOCK = RLock()
HEADERS = {"User-Agent": f"LumenLauncher/{VERSION} (+https://github.com/nelelee3-collab/LumenLauncher)"}
VERSIONS = ("1.21.1", "1.20.1", "1.21.4")
PROJECT_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
STARTER = {"id":"first-light","name":"Первый свет","version":"1.21.1","loader":"fabric","files":{},"visuals":False}


def fetch(url, **kw):
    r = requests.get(url, headers=HEADERS, timeout=(10, 35), **kw)
    r.raise_for_status()
    return r


def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(content)
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def save(path, data):
    atomic(path, json.dumps(data, ensure_ascii=False, indent=2).encode())


def read(path, default=None):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return default


def state():
    with LOCK:
        p = DATA / "library.json"
        if not p.exists():
            save(p, {"profiles":[STARTER], "selected":STARTER["id"], "servers":[], "translate":True, "memory":4, "autoUpdate":True})
        return read(p)


def change(function):
    with LOCK:
        s = state()
        result = function(s)
        save(DATA / "library.json", s)
        return result


def profile(s, pid):
    for item in s["profiles"]:
        if item["id"] == pid:
            return item
    raise ValueError("Сборка не найдена.")


def game_dir(p):
    return DATA / "instances" / p["id"]


def checksum(path, algorithm):
    with path.open("rb") as f:
        return hashlib.file_digest(f, algorithm).hexdigest()


def download(url, path, digest, algorithm="sha512"):
    if not url.startswith("https://") or not re.fullmatch(r"[a-fA-F0-9]+", digest):
        raise ValueError("Источник не передал контрольную сумму.")
    if path.is_file() and checksum(path, algorithm) == digest:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
    try:
        h = hashlib.new(algorithm)
        with fetch(url, stream=True) as response, tmp.open("wb") as out:
            for chunk in response.iter_content(256 * 1024):
                h.update(chunk)
                out.write(chunk)
        if h.hexdigest() != digest:
            raise ValueError("Файл не прошёл проверку целостности. Повтори загрузку.")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def title(value):
    value = str(value).strip()
    if not 1 <= len(value) <= 48 or any(ord(c)<32 for c in value):
        raise ValueError("Введите название длиной от 1 до 48 символов.")
    return value
