"""A self-hosted friends room. Network messages are authenticated and encrypted per member."""
import base64
import ipaddress
import json
import re
import secrets
import sqlite3
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests
from cryptography.fernet import Fernet

from .account import protect
from .common import DATA, atomic, title
from .game import lan_ip

PORT = 28462


def encode(data):
    return json.dumps(data,ensure_ascii=False).encode()


class Room:
    def __init__(self, directory=DATA):
        self.dir=directory
        self.dir.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock()
        self.server=None
        self.invites={}
        self.session=self.load("social-client")
        self.network=requests.Session()
        self.network.trust_env=False

    def load(self,name):
        p=self.dir/(name+".bin")
        return json.loads(protect(p.read_bytes(),True)) if p.exists() else {}

    def store(self,name,data):
        atomic(self.dir/(name+".bin"),protect(encode(data)))

    def db(self):
        db=sqlite3.connect(self.dir/"room.sqlite",timeout=8)
        db.row_factory=sqlite3.Row
        return db

    def setup(self):
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS member(id TEXT PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, key BLOB, seen INTEGER);
            CREATE TABLE IF NOT EXISTS friend(a TEXT,b TEXT,accepted INTEGER,PRIMARY KEY(a,b));
            CREATE TABLE IF NOT EXISTS msg(id INTEGER PRIMARY KEY, author TEXT, recipient TEXT, body TEXT, sent INTEGER);
            CREATE TABLE IF NOT EXISTS used(nonce TEXT PRIMARY KEY, until INTEGER);
            """)

    def enroll(self,db,name):
        who=uuid.uuid4().hex
        key=Fernet.generate_key()
        db.execute("INSERT INTO member VALUES(?,?,?,?)",(who,title(name),protect(key),int(time.time())))
        return {"id":who,"key":key.decode()}

    def host(self,name,address="",port=PORT):
        with self.lock:
            ip=str(ipaddress.IPv4Address(address or lan_ip()))
            if not self.server:
                self.setup()
                room=self
                class Handler(BaseHTTPRequestHandler):
                    def log_message(self,*args):
                        pass
                    def setup(self):
                        super().setup()
                        self.connection.settimeout(8)
                    def do_POST(self):
                        try:
                            n=int(self.headers.get("Content-Length",0))
                            if not 1<=n<=16000 or not re.fullmatch(r"/(join|member)/[0-9a-f]{32}",self.path):
                                raise ValueError()
                            raw=self.rfile.read(n)
                            body=room.incoming(self.path,raw)
                            self.send_response(200)
                        except Exception:
                            body=b""
                            self.send_response(403)
                        self.send_header("Content-Length",str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                server=ThreadingHTTPServer(("0.0.0.0",port),Handler)
                try:
                    owner=self.load("social-owner")
                    if not owner:
                        with self.db() as db:
                            owner=self.enroll(db,name)
                        self.store("social-owner",owner)
                    self.server=server
                except BaseException:
                    server.server_close()
                    raise
                threading.Thread(target=server.serve_forever,daemon=True).start()
            owner=self.load("social-owner")
            self.session={**owner,"server":"127.0.0.1","port":self.server.server_port}
            self.store("social-client",self.session)
            iid=uuid.uuid4().hex
            key=Fernet.generate_key()
            self.invites={k:v for k,v in self.invites.items() if v[1]>time.time()}
            self.invites[iid]=(key,time.time()+900)
            code={"server":ip,"port":self.server.server_port,"id":iid,"key":key.decode()}
            return "LUMEN-"+base64.urlsafe_b64encode(encode(code)).decode().rstrip("=")

    def incoming(self,path,raw):
        _,mode,who=path.split("/")
        now=int(time.time())
        with self.lock,self.db() as db:
            if mode=="join":
                key,expires=self.invites[who]
                if expires<now:
                    raise ValueError()
            else:
                key=protect(db.execute("SELECT key FROM member WHERE id=?",(who,)).fetchone()[0],True)
            f=Fernet(key)
            req=json.loads(f.decrypt(raw,ttl=90))
            try:
                if mode=="join":
                    result=self.enroll(db,req["name"])
                    del self.invites[who]
                else:
                    db.execute("DELETE FROM used WHERE until<?",(now,))
                    db.execute("INSERT INTO used VALUES(?,?)",(uuid.UUID(req["nonce"]).hex,now+120))
                    db.execute("UPDATE member SET seen=? WHERE id=?",(now,who))
                    result=self.action(db,who,req,now)
                answer={"ok":True,"data":result}
            except (ValueError,sqlite3.IntegrityError) as e:
                answer={"ok":False,"error": str(e) if isinstance(e,ValueError) else "Имя уже занято или запрос уже выполнен."}
            return f.encrypt(encode(answer))

    def action(self,db,who,req,now):
        act=req["act"]
        peer=req.get("peer","")
        if act=="list":
            members=[dict(r) for r in db.execute("SELECT id,name,seen FROM member ORDER BY name")]
            friends=[dict(r) for r in db.execute("SELECT * FROM friend WHERE a=? OR b=?",(who,who))]
            msgs=[dict(r) for r in db.execute("SELECT * FROM (SELECT * FROM msg WHERE recipient='' OR recipient=? OR author=? ORDER BY id DESC LIMIT 100) ORDER BY id",(who,who))]
            return {"me":who,"members":members,"friends":friends,"messages":msgs}
        if peer and (peer==who or not db.execute("SELECT 1 FROM member WHERE id=?",(peer,)).fetchone()):
            raise ValueError("Участник не найден.")
        if act=="friend" and peer:
            reverse=db.execute("UPDATE friend SET accepted=1 WHERE a=? AND b=?",(peer,who))
            if not reverse.rowcount:
                db.execute("INSERT OR IGNORE INTO friend VALUES(?,?,0)",(who,peer))
        elif act=="message":
            msg=str(req.get("body","")).strip()
            if not 1<=len(msg)<=1000:
                raise ValueError("Сообщение должно содержать от 1 до 1000 символов.")
            if peer and not db.execute("SELECT 1 FROM friend WHERE accepted=1 AND ((a=? AND b=?) OR (a=? AND b=?))",(who,peer,peer,who)).fetchone():
                raise ValueError("Сначала примите заявку в друзья.")
            db.execute("INSERT INTO msg(author,recipient,body,sent) VALUES(?,?,?,?)",(who,peer,msg,now))
        else:
            raise ValueError("Неизвестное действие.")
        return True

    def send(self,s,mode,req):
        ip=ipaddress.IPv4Address(s["server"])
        if ip.is_multicast or ip.is_unspecified:
            raise ValueError("Некорректный адрес комнаты.")
        port=int(s["port"])
        if not 1024<=port<=65535 or not re.fullmatch("[0-9a-f]{32}",s["id"]):
            raise ValueError("Некорректный код комнаты.")
        f=Fernet(s["key"].encode())
        payload=f.encrypt(encode({**req,"nonce":uuid.uuid4().hex}))
        resp=self.network.post(f"http://{ip}:{port}/{mode}/{s['id']}",data=payload,timeout=(4,8),allow_redirects=False)
        if resp.status_code!=200:
            raise ValueError("Код недействителен. Попросите новое приглашение.")
        reply=json.loads(f.decrypt(resp.content,ttl=90))
        if not reply["ok"]:
            raise ValueError(reply["error"])
        return reply["data"]

    def join(self,name,code):
        if not code.startswith("LUMEN-") or len(code)>2048:
            raise ValueError("Введите код приглашения LUMEN.")
        s=json.loads(base64.urlsafe_b64decode(code[6:].strip()+"==="))
        member=self.send(s,"join",{"name":title(name)})
        self.session={**member,"server":s["server"],"port":s["port"]}
        self.store("social-client",self.session)

    def call(self,action,peer="",body=""):
        if not self.session:
            raise ValueError("Создайте комнату или примите приглашение.")
        return self.send(self.session,"member",{"act":action,"peer":peer,"body":body})

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server=None

