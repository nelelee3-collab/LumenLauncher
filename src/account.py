import ctypes
import json
import uuid
from ctypes import wintypes

import requests

from .common import DATA, HEADERS, LOCK, atomic

SESSION = DATA / "account.bin"

class Blob(ctypes.Structure):
    _fields_ = [("size",wintypes.DWORD),("data",ctypes.POINTER(ctypes.c_ubyte))]


def protect(raw, decrypt=False):
    buffer = ctypes.create_string_buffer(raw,len(raw))
    src = Blob(len(raw),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)))
    out = Blob()
    func = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not func(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):
        raise ValueError("Windows не смогла открыть защищённое хранилище.")
    try:
        return ctypes.string_at(out.data,out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)


def session():
    with LOCK:
        return json.loads(protect(SESSION.read_bytes(),True)) if SESSION.exists() else {}


def request(action, payload):
    r = requests.post("https://authserver.ely.by/auth/"+action, json=payload, headers=HEADERS,timeout=20)
    if r.status_code != 200:
        try:
            msg=r.json().get("errorMessage","")
        except ValueError:
            msg=""
        if "two factor" in msg.lower():
            raise ValueError("Введите код из приложения двухфакторной аутентификации.")
        if r.status_code in (401,403):
            raise ValueError("Ely.by отклонил вход. Проверьте данные и код или войдите заново.")
        r.raise_for_status()
    data = r.json()
    saved = {k:data[k] for k in ("accessToken","clientToken","selectedProfile")}
    atomic(SESSION,protect(json.dumps(saved).encode()))
    return saved


def login(name,password,otp):
    if not name.strip() or not password:
        raise ValueError("Введите логин и пароль Ely.by.")
    with LOCK:
        return request("authenticate",{"username":name.strip(),"password":password+(":"+otp.strip() if otp.strip() else ""),
            "clientToken":str(uuid.uuid4()),"agent":{"name":"Minecraft","version":1}})["selectedProfile"]["name"]


def fresh():
    with LOCK:
        old=session()
        if not old:
            raise ValueError("Войдите в Ely.by, чтобы запустить Minecraft.")
        return request("refresh",{k:old[k] for k in ("accessToken","clientToken")})


def logout():
    with LOCK:
        s=session()
        if s:
            try:
                requests.post("https://authserver.ely.by/auth/invalidate",json={k:s[k] for k in ("clientToken","accessToken")},timeout=5)
            except requests.RequestException:
                pass
        SESSION.unlink(missing_ok=True)

