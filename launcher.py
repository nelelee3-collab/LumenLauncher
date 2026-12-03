import base64
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import requests
import webview

from src import account, catalog, game, updater
from src.common import BUNDLE, DATA, VERSION, VERSIONS, change, game_dir, profile, state
from src.social import Room


class Launcher:
    def __init__(self):
        self._room=Room()
        self._mutex=threading.Lock()
        self._job={"busy":False,"text":"","sequence":0,"error":False}
        self._update=""; self._staged=None
        self._window=None
        self._closed=False

    def _status(self,text):
        self._job={**self._job,"text":str(text)}

    def _background(self,fn):
        if not self._mutex.acquire(blocking=False):
            raise ValueError("Дождитесь завершения текущей операции.")
        seq=self._job["sequence"]+1
        self._job={"busy":True,"text":"Подготовка…","sequence":seq,"error":False}
        def task():
            try:
                result=fn()
                self._job={"busy":False,"text":result or "Готово","sequence":seq,"error":False}
            except Exception as e:
                self._job={"busy":False,"text":self._error(e),"sequence":seq,"error":True}
            finally:
                self._mutex.release()
        threading.Thread(target=task,daemon=True).start()
        return True

    def _error(self,e):
        if isinstance(e,requests.HTTPError):
            return "Сервис вернул ошибку HTTP "+str(e.response.status_code)+"."
        if isinstance(e,requests.RequestException):
            return "Не удалось связаться с сервисом. Проверьте подключение и адрес."
        if isinstance(e,(ValueError,OSError)):
            return str(e)[:350]
        return "Не удалось завершить операцию ("+type(e).__name__+")."

    def _snapshot(self):
        s=state()
        s.update(version=VERSION,versions=VERSIONS,account=account.session().get("selectedProfile",{}).get("name",""),job=self._job,
                 update=self._update,staged=bool(self._staged),room=bool(self._room.session),hosting=bool(self._room.server),ip=game.lan_ip())
        for server in s["servers"]:
            proc=game.SERVERS.get(server["id"])
            server["running"]=bool(proc and proc.poll() is None)
        for p in s["profiles"]:
            proc=game.CLIENTS.get(p["id"])
            p["running"]=bool(proc and proc.poll() is None)
        return s

    def _updates(self):
        info=updater.check()
        self._update=info["status"]
        if info.get("version") and getattr(sys,"frozen",False):
            self._staged=updater.stage(info)
            self._update=info["version"]+" готова. Обновление установится при выходе."
        return self._update

    def _autocheck(self):
        if state()["autoUpdate"] and updater.repository():
            try:
                self._updates()
            except Exception as e:
                self._update=self._error(e)

    def call(self,op,args=None):
        try:
            return {"ok":True,"data":self._dispatch(op,args or {})}
        except Exception as e:
            return {"ok":False,"error":self._error(e)}

    def _dispatch(self,op,a):
        if op=="state":
            return self._snapshot()
        if op=="poll":
            return self._job
        if op=="select":
            def select(s):
                s["selected"]=profile(s,a["id"])["id"]
            change(select)
        elif op=="create":
            return game.create(a["name"],a["version"],a["loader"])
        elif op in ("install","repair","play","visuals","backup"):
            pid=a["id"]
            p=profile(state(),pid)
            game.ensure_idle(pid)
            def run():
                if op=="install":
                    return catalog.install(pid,a["key"],a["version"],self._status)
                if op=="repair":
                    _,count=game.prepare(p,self._status)
                    return f"Сборка проверена. Восстановлено файлов дополнений: {count}."
                if op=="play":
                    return game.launch(pid,self._status,a.get("server",""))
                if op=="visuals":
                    game.visuals(p,bool(a["enabled"]))
                    return "Настройки визуалов сохранены."
                return "Архив миров сохранён · "+game.backup(pid)
            return self._background(run)
        elif op=="folder":
            folders={"skins":DATA/"skins","backups":DATA/"backups"}
            if a["kind"]=="game":
                dest=game_dir(profile(state(),a["id"]))
            elif a["kind"]=="server":
                dest=DATA/"servers"/game.get_server(a["id"])["id"]
            else:
                dest=folders[a["kind"]]
            dest.mkdir(parents=True,exist_ok=True)
            os.startfile(dest)
        elif op=="search":
            return catalog.search(a["kind"],a.get("query",""),a.get("offset",0))
        elif op=="detail":
            p=catalog.detail(a["key"])
            p["body"]=catalog.plain(p["body"])
            return p
        elif op=="versions":
            return [{"id":v["id"],"name":v["name"]} for v in catalog.versions(a["id"],a["key"],a["kind"])]
        elif op=="translate":
            return catalog.translate(a["text"])
        elif op=="login":
            return account.login(a["name"],a["password"],a.get("otp",""))
        elif op=="logout":
            account.logout()
        elif op=="skin":
            return game.skin(a["name"],bool(a.get("keep")))
        elif op=="settings":
            change(lambda s:s.update(translate=bool(a["translate"]),memory=min(12,max(2,int(a["memory"]))),autoUpdate=bool(a["autoUpdate"])))
        elif op=="update":
            return self._background(self._updates)
        elif op=="server-create":
            return game.server_create(a["name"],a["version"],a["port"],a["agree"])
        elif op=="server-start":
            return self._background(lambda:game.server_start(a["id"],self._status))
        elif op=="server-stop":
            return game.server_stop(a["id"])
        elif op=="room-host":
            return self._room.host(a["name"],a.get("ip",""))
        elif op=="room-join":
            return self._room.join(a["name"],a["code"].strip())
        elif op in ("room-list","room-message","room-friend"):
            return self._room.call(op[5:],a.get("peer",""),a.get("body",""))
        elif op=="external":
            urls={"ely":"https://ely.by/skins","register":"https://account.ely.by/register","eula":"https://www.minecraft.net/eula"}
            if a["key"]=="project" and a["kind"] in catalog.FOLDERS:
                url=f"https://modrinth.com/{a['kind']}/{catalog.project_key(a['slug'])}"
            else:
                url=urls[a["key"]]
            webbrowser.open(url)
        else:
            raise ValueError("Неизвестная команда.")

    def _closing(self):
        if self._closed:
            return
        if self._job["busy"]:
            if self._window.create_confirmation_dialog("Завершить работу?", "Закрыть лаунчер после завершения текущей операции?"):
                def after_job():
                    with self._mutex:
                        pass
                    self._window.destroy()
                threading.Thread(target=after_job,daemon=True).start()
            return False
        return self._finish()

    def _finish(self):
        self._closed=True
        for sid in list(game.SERVERS):
            try:
                game.server_stop(sid)
            except OSError:
                pass
        self._room.close()
        if self._staged:
            updater.apply(self._staged)
        return True


def page():
    ui=BUNDLE/"ui"
    template=(ui/"index.html").read_text(encoding="utf-8")
    css=(ui/"style.css").read_text(encoding="utf-8")
    font=base64.b64encode((ui/"inter.ttf").read_bytes()).decode()
    css=css.replace("FONT_SOURCE","data:font/ttf;base64,"+font)
    scripts="\n".join((ui/n).read_text(encoding="utf-8") for n in ("icons.js","scene.js","app.js"))
    return template.replace("/* STYLE */",css).replace("/* APP */",scripts)


if __name__=="__main__":
    mutex=ctypes.windll.kernel32.CreateMutexW(None,False,"Local\\LumenLauncher-"+hashlib.sha256(str(DATA).lower().encode()).hexdigest()[:20])
    if ctypes.windll.kernel32.GetLastError()==183:
        ctypes.windll.user32.MessageBoxW(None,"Лаунчер уже открыт.","Lumen",64)
        sys.exit()
    app=Launcher()
    win=webview.create_window("Lumen · Minecraft Launcher",html=page(),js_api=app,width=1250,height=820,min_size=(920,640),background_color="#101512")
    app._window=win
    win.events.closing+=app._closing
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"]=True
    webview.start(app._autocheck,gui="edgechromium",private_mode=False,storage_path=str(DATA/"webview"))

