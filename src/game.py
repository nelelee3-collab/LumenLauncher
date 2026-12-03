import base64
import io
import os
import re
import shutil
import socket
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import minecraft_launcher_lib as mc
from PIL import Image

from . import account, catalog
from .common import BUNDLE, DATA, VERSION, VERSIONS, atomic, change, checksum, download, fetch, game_dir, profile, read, save, state, title

CORE = DATA/"minecraft"
NO_WINDOW = getattr(subprocess,"CREATE_NO_WINDOW",0)
CLIENTS = {}
SERVERS = {}
AGENT_SHA = "9c7f4343e6c82034958ffb48c14a2cb0c85928be7283103ce17da00c6d5a7b10"
AGENT_URL = "https://github.com/yushijinhun/authlib-injector/releases/download/v1.2.8/authlib-injector-1.2.8.jar"


def agent():
    jar=DATA/"tools"/"authlib-injector-1.2.8.jar"
    download(AGENT_URL,jar,AGENT_SHA,"sha256")
    return jar


def create(name,version,loader):
    if version not in VERSIONS or loader not in ("fabric","vanilla"):
        raise ValueError("Неизвестная версия Minecraft или загрузчик.")
    p={"id":uuid.uuid4().hex,"name":title(name),"version":version,"loader":loader,"files":{},"visuals":False}
    def add(s):
        s["profiles"].append(p)
        s["selected"]=p["id"]
    change(add)
    return p["id"]


def ensure_idle(pid):
    proc=CLIENTS.get(pid)
    if proc and proc.poll() is None:
        raise ValueError("Закройте Minecraft перед изменением этой сборки.")


def visuals(p, enabled):
    if enabled and (p["version"],p["loader"])!=("1.21.1","fabric"):
        raise ValueError("Визуалы работают в Minecraft 1.21.1 с Fabric.")
    dest=game_dir(p)/"mods"/"lumen-visuals.jar"
    if enabled:
        source=BUNDLE/"assets"/"lumen-visuals-0.1.1.jar"
        if not source.exists():
            raise ValueError("Мод визуалов отсутствует в поставке.")
        if not dest.exists() or checksum(dest,"sha256")!=checksum(source,"sha256"):
            atomic(dest,source.read_bytes())
    else:
        dest.unlink(missing_ok=True)
    if p.get("visuals"):
        (dest.parent/"lumen-visuals-0.1.0.jar").unlink(missing_ok=True)
    change(lambda s:profile(s,p["id"]).update(visuals=bool(enabled)))


def prepare(p,status):
    version=p["version"]
    status("Проверка Minecraft "+version)
    # Fetch authoritative metadata even when an existing local manifest was truncated.
    manifest=fetch("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json").json()
    item=next(v for v in manifest["versions"] if v["id"]==version)
    download(item["url"],CORE/"versions"/version/(version+".json"),item["sha1"],"sha1")
    callbacks={"setStatus":lambda t:status("Minecraft · "+str(t)[:100])}
    mc.install.install_minecraft_version(version,CORE,callback=callbacks)
    if p["loader"]=="fabric":
        loader=p.get("loaderVersion")
        if not loader:
            entries=fetch("https://meta.fabricmc.net/v2/versions/loader/"+version).json()
            loader=next(v["loader"]["version"] for v in entries if v["loader"]["stable"])
        fid=f"fabric-loader-{loader}-{version}"
        meta=fetch(f"https://meta.fabricmc.net/v2/versions/loader/{version}/{loader}/profile/json").json()
        if meta["id"]!=fid:
            raise ValueError("Fabric вернул неожиданный профиль.")
        for lib in meta["libraries"]:
            group, artifact, release = lib["name"].split(":")
            rel = "/".join([group.replace(".","/"),artifact,release,f"{artifact}-{release}.jar"])
            url = lib["url"].rstrip("/")+"/"+rel
            digest = lib.get("sha256") or fetch(url+".sha256").text.strip().split()[0]
            download(url,CORE/"libraries"/rel,digest,"sha256")
        save(CORE/"versions"/fid/(fid+".json"),meta)
        mc.install.install_minecraft_version(fid,CORE,callback=callbacks)
        if p.get("loaderVersion")!=loader:
            change(lambda s:profile(s,p["id"]).update(loaderVersion=loader))
        version=fid
    repaired=catalog.repair(p,status)
    if p.get("visuals"):
        visuals(p,True)
    return version,repaired


def launch(pid,status,server=""):
    ensure_idle(pid)
    p=profile(state(),pid)
    session=account.fresh()
    v,_=prepare(p,status)
    root=game_dir(p)
    root.mkdir(parents=True,exist_ok=True)
    options={"username":session["selectedProfile"]["name"],"uuid":session["selectedProfile"]["id"],"token":session["accessToken"],
             "gameDirectory":str(root),"launcherName":"Lumen","launcherVersion":VERSION,
             "jvmArguments":[f"-Xmx{state()['memory']}G",f"-javaagent:{agent()}=ely.by"]}
    if server:
        options["quickPlayMultiplayer"]=endpoint(server)
    command=mc.command.get_minecraft_command(v,CORE,options)
    with (root/"launcher.log").open("ab") as log:
        proc=subprocess.Popen(command,cwd=root,stdout=log,stderr=log,creationflags=NO_WINDOW)
    CLIENTS[pid]=proc
    return "Minecraft запускается · "+p["name"]


def backup(pid):
    p=profile(state(),pid)
    ensure_idle(pid)
    saves=game_dir(p)/"saves"
    if not saves.is_dir() or not any(saves.iterdir()):
        raise ValueError("В этой сборке пока нет сохранённых миров.")
    dest=DATA/"backups"/pid/(datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")+".zip")
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_suffix(".part")
    try:
        with ZipFile(temp,"w",ZIP_DEFLATED) as z:
            for path in saves.rglob("*"):
                if path.is_file() and path.resolve().is_relative_to(saves.resolve()):
                    z.write(path,path.relative_to(saves.parent))
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    return str(dest)


def endpoint(value):
    value=str(value).strip()
    if not re.fullmatch(r"[a-zA-Z0-9.-]+(?::\d{1,5})?",value) or (":" in value and not 0<int(value.split(":")[1])<65536):
        raise ValueError("Введите адрес сервера, например 192.168.1.5:25565.")
    return value


def lan_ip():
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1",9))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def server_create(name,version,port,agree):
    if agree is not True:
        raise ValueError("Для создания сервера нужно принять EULA Minecraft.")
    if version not in VERSIONS or not 1024<=int(port)<=65535:
        raise ValueError("Проверьте версию Minecraft и порт (1024–65535).")
    server={"id":uuid.uuid4().hex,"name":title(name),"version":version,"port":int(port)}
    if any(s["port"]==server["port"] for s in state()["servers"]):
        raise ValueError("Этот порт уже занят другим сервером лаунчера.")
    root=DATA/"servers"/server["id"]
    atomic(root/"eula.txt",b"eula=true\n")
    atomic(root/"server.properties",f"server-port={int(port)}\nonline-mode=true\nenforce-secure-profile=false\nmax-players=12\nmotd=Lumen Launcher\n".encode())
    change(lambda s:s["servers"].append(server))
    return server["id"]


def get_server(sid):
    return next(s for s in state()["servers"] if s["id"]==sid)


def server_start(sid,status):
    s=get_server(sid)
    root=DATA/"servers"/sid
    if sid in SERVERS and SERVERS[sid].poll() is None:
        raise ValueError("Сервер уже работает.")
    status("Загрузка сервера Minecraft "+s["version"])
    manifest=fetch("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json").json()
    meta=fetch(next(v["url"] for v in manifest["versions"] if v["id"]==s["version"])).json()
    jar=meta["downloads"]["server"]
    download(jar["url"],root/"server.jar",jar["sha1"],"sha1")
    runtime=meta["javaVersion"]["component"]
    mc.runtime.install_jvm_runtime(runtime,CORE,callback={"setStatus":status})
    java=mc.runtime.get_executable_path(runtime,CORE)
    if not java:
        raise ValueError("Не найдена Java для сервера.")
    with (root/"console.log").open("ab") as log:
        proc=subprocess.Popen([str(java),"-Xmx2G",f"-javaagent:{agent()}=ely.by","-jar","server.jar","nogui"],
                               cwd=root,stdin=subprocess.PIPE,stdout=log,stderr=log,creationflags=NO_WINDOW)
    SERVERS[sid]=proc
    return "Сервер запускается · "+lan_ip()+":"+str(s["port"])


def server_stop(sid):
    proc=SERVERS.get(sid)
    if proc and proc.poll() is None:
        proc.stdin.write(b"stop\n")
        proc.stdin.flush()
        return "Сервер сохраняет мир и завершает игру."
    return "Сервер остановлен."


def skin(name,keep):
    if not re.fullmatch(r"[A-Za-z0-9_]{1,16}",name):
        raise ValueError("Введите игровой ник от 1 до 16 символов.")
    r=fetch("https://skinsystem.ely.by/skins/"+name+".png")
    with Image.open(io.BytesIO(r.content)) as img:
        if img.format!="PNG" or img.size not in ((64,64),(64,32)):
            raise ValueError("Сервис вернул неподдерживаемую текстуру.")
        pic=img.convert("RGBA")
        head=pic.crop((8,8,16,16))
        head.alpha_composite(pic.crop((40,8,48,16)))
        buf=io.BytesIO()
        head.resize((128,128),Image.Resampling.NEAREST).save(buf,"PNG")
    if keep:
        atomic(DATA/"skins"/(name+".png"),r.content)
    return {"head":"data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode(),"name":name}

