import os
import re
import subprocess
import sys
from pathlib import Path

from .common import BUNDLE, DATA, ROOT, VERSION, download, fetch, read

def repository():
    options=read(BUNDLE/"assets"/"channel.json",{})
    return options.get("repository","")


def check():
    repo=repository()
    if not repo:
        return {"status":"Канал обновлений подключится после первой публикации на GitHub."}
    if not re.fullmatch(r"[\w.-]+/[\w.-]+",repo):
        raise ValueError("Некорректный канал обновлений.")
    release=fetch(f"https://api.github.com/repos/{repo}/releases/latest").json()
    tag=release["tag_name"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+",tag):
        raise ValueError("Неподдерживаемая версия выпуска.")
    number=lambda s:tuple(map(int,s.lstrip("v").split(".")))
    if number(tag)<=number(VERSION):
        return {"status":"Установлена последняя версия · "+VERSION}
    a=next((x for x in release["assets"] if x["name"]=="LumenLauncher.exe"),{})
    if a.get("browser_download_url")!=f"https://github.com/{repo}/releases/download/{tag}/LumenLauncher.exe" or not re.fullmatch(r"sha256:[a-f0-9]{64}",a.get("digest") or ""):
        raise ValueError("В выпуске отсутствует проверяемый файл лаунчера.")
    return {"status":"Доступно обновление "+tag,"version":tag,"url":a["browser_download_url"],"hash":a["digest"][7:]}


def stage(info):
    if not getattr(sys,"frozen",False):
        raise ValueError("Установка обновлений доступна в собранном EXE.")
    dest=DATA/"updates"/info["version"]/"LumenLauncher.exe"
    download(info["url"],dest,info["hash"],"sha256")
    return dest


def apply(staged):
    import shutil
    script=DATA/"updates"/"replace.ps1"
    shutil.copyfile(BUNDLE/"tools"/"replace.ps1",script)
    # A onefile build has a parent bootloader that also holds the EXE open.
    subprocess.Popen(["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(script),
        str(os.getpid()),str(staged),sys.executable],creationflags=subprocess.CREATE_NO_WINDOW,cwd=ROOT)

