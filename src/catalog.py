from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from .common import DATA, PROJECT_ID, change, download, fetch, game_dir, profile, read, save, state

API = "https://api.modrinth.com/v2"
FOLDERS = {"mod":"mods", "shader":"shaderpacks", "resourcepack":"resourcepacks"}
LABELS = {"mod":"Мод","shader":"Шейдер","resourcepack":"Ресурспак"}


def project_key(value):
    if not PROJECT_ID.fullmatch(str(value)):
        raise ValueError("Некорректный идентификатор проекта.")
    return value


def search(kind, query="", offset=0):
    if kind not in FOLDERS:
        raise ValueError("Выберите раздел каталога.")
    result = fetch(API + "/search", params={"query":str(query)[:150], "facets":json.dumps([["project_type:"+kind]]), "index":"relevance" if query else "downloads","limit":18,"offset":max(0,int(offset))}).json()
    keys = ("project_id","slug","title","description","icon_url","downloads","author")
    return {"total":result["total_hits"],"hits":[{k:p.get(k) for k in keys} for p in result["hits"]]}


def detail(key):
    p = fetch(f"{API}/project/{project_key(key)}").json()
    return {k:p.get(k) for k in ("id","slug","title","description","body","icon_url","gallery","project_type","downloads","license")}


def plain(markdown):
    from html.parser import HTMLParser
    class Text(HTMLParser):
        def __init__(self):
            super().__init__()
            self.data = []
        def handle_data(self, d):
            self.data.append(d)
        def handle_starttag(self, tag, attrs):
            if tag in ("p","br","h1","h2","h3","div","li"):
                self.data.append("\n")
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown)
    md = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    parser = Text()
    parser.feed(md)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"(?m)^[#>*]+\s*", "", "".join(parser.data))).strip()


def translate(text):
    text = plain(text)
    if not text or len(re.findall(r"[А-Яа-яЁё]",text)) > len(re.findall("[A-Za-z]",text)) / 2:
        return text
    cache = DATA / "translations" / (hashlib.sha256(text.encode()).hexdigest()+".json")
    if cache.exists():
        return read(cache)
    blocks, current = [], ""
    for word in re.findall(r"\S+\s*", text):
        if len((current+word).encode()) > 480 and current:
            blocks.append(current)
            current = ""
        if len(word.encode()) > 480:
            blocks.append(word)
        else:
            current += word
    if current:
        blocks.append(current)
    result = []
    for block in blocks:
        if len(block.encode()) > 480 or not re.search("[A-Za-z]",block):
            result.append(block)
            continue
        r = fetch("https://api.mymemory.translated.net/get", params={"q":block.strip(),"langpair":"en|ru"}).json()
        if int(r.get("responseStatus",0)) != 200 or r.get("quotaFinished"):
            raise ValueError("Сервис перевода временно недоступен. Доступен оригинал.")
        result.append(html.unescape(r["responseData"]["translatedText"])+("\n\n" if "\n" in block[-3:] else " "))
    answer = "".join(result).strip()
    save(cache,answer)
    return answer


def versions(pid, key, kind):
    p = profile(state(), pid)
    params = {"game_versions":json.dumps([p["version"]])}
    if kind == "mod":
        if p["loader"] == "vanilla":
            return []
        params["loaders"] = json.dumps([p["loader"]])
    return fetch(f"{API}/project/{project_key(key)}/version", params=params).json()


def install(pid, key, version_id, status):
    p = profile(state(),pid)
    current = p["files"]
    pending = {}
    seen = set()
    def resolve(project_id, exact=None):
        info = detail(project_id)
        project_id = info["id"]
        kind = info["project_type"]
        if kind not in FOLDERS:
            raise ValueError("Этот тип дополнений не поддерживается.")
        if project_id in pending or project_id in seen:
            if exact and pending.get(project_id,{}).get("version_id",exact) != exact:
                raise ValueError("Зависимости требуют разные версии одного мода.")
            return
        seen.add(project_id)
        compatible = versions(pid,project_id,kind)
        if not exact:
            compatible.sort(key=lambda v: v["version_type"] != "release")
        v = next((v for v in compatible if not exact or v["id"]==exact),None)
        if not v:
            raise ValueError("Нет совместимой версии для "+info["title"]+" и этой сборки.")
        file = next((f for f in v["files"] if f["primary"]),v["files"][0])
        name = file["filename"]
        if Path(name).name != name or ":" in name or not name.lower().endswith(".jar" if kind=="mod" else ".zip") or urlparse(file["url"]).hostname!="cdn.modrinth.com":
            raise ValueError("Неподдерживаемый файл проекта.")
        rel = FOLDERS[kind]+"/"+name
        if any(other!=project_id and item["path"].casefold()==rel.casefold() for other,item in {**current,**pending}.items()):
            raise ValueError("У двух проектов одинаковое имя файла.")
        pending[project_id] = {"title":info["title"],"kind":kind,"version_id":v["id"],"version":v["version_number"],"path":rel,"url":file["url"],"hash":file["hashes"]["sha512"]}
        for dep in v["dependencies"]:
            if dep["dependency_type"] != "required":
                continue
            did = dep.get("project_id")
            target = dep.get("version_id")
            if not did and target:
                did = fetch(f"{API}/version/{project_key(target)}").json()["project_id"]
            if not did:
                raise ValueError("Не удалось определить обязательную зависимость.")
            if did in current and (not target or current[did]["version_id"]==target) and did not in pending:
                continue
            resolve(did,target)
        # Shader rendering on Fabric needs Iris. Its declared dependencies follow above.
        if kind=="shader" and p["loader"]=="fabric":
            resolve("iris")
        if kind=="shader" and p["loader"]=="vanilla":
            raise ValueError("Для шейдеров выберите сборку Fabric. Лаунчер установит Iris.")
    resolve(key,version_id)
    import shutil
    import tempfile
    from .common import checksum
    with tempfile.TemporaryDirectory(dir=DATA) as stage:
        base = Path(stage)
        for k,f in pending.items():
            status("Загрузка · "+f["title"])
            download(f["url"],base/k,f["hash"])
        # Preserve unmanaged files and stage every replacement before changing the profile.
        root = game_dir(p)
        changes = {}
        for k,f in pending.items():
            dest = root/f["path"]
            if dest.exists() and (k not in current or current[k]["path"]!=f["path"]) and checksum(dest,"sha512")!=f["hash"]:
                raise ValueError("Файл с этим именем уже есть в папке сборки.")
            changes[dest] = base/k
            if k in current and current[k]["path"] != f["path"]:
                changes.setdefault(root/current[k]["path"],None)
        backups = {}
        try:
            for i,(dest,source) in enumerate(changes.items()):
                dest.parent.mkdir(parents=True,exist_ok=True)
                if dest.exists():
                    bak=base/f"old-{i}"
                    dest.replace(bak)
                    backups[dest]=bak
                else:
                    backups[dest]=None
                if source:
                    source.replace(dest)
            change(lambda s:profile(s,pid)["files"].update(pending))
        except BaseException:
            for dest,bak in reversed(list(backups.items())):
                dest.unlink(missing_ok=True)
                if bak:
                    bak.replace(dest)
            raise
    return "Установлено · " + ", ".join(f["title"] for f in pending.values())


def repair(p, status):
    fixed = 0
    for f in p["files"].values():
        status("Проверка · "+f["title"])
        fixed += download(f["url"],game_dir(p)/f["path"],f["hash"])
    return fixed
