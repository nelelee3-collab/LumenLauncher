"""Build a portable x64 Windows executable beside its writable data directory."""
import argparse
import importlib.metadata as metadata
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.common import VERSION,save

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repository",default="nelelee3-collab/LumenLauncher")
    args=parser.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+",args.repository):
        parser.error("Expected GitHub owner/repository")
    os.chdir(ROOT)
    save(ROOT/"assets/channel.json",{"repository":args.repository})
    if not (ROOT/"assets/lumen-visuals-0.1.0.jar").is_file():
        parser.error("Build visuals first and copy the remapped JAR into assets.")
    art=ROOT/"work"/"package"
    art.mkdir(parents=True,exist_ok=True)
    icon=Image.new("RGBA",(256,256))
    draw=ImageDraw.Draw(icon)
    draw.rounded_rectangle((0,0,255,255),radius=50,fill="#18251c")
    draw.polygon([(128,30),(212,74),(128,117),(44,74)],fill="#d1f6a0")
    draw.polygon([(44,74),(128,117),(128,220),(44,174)],fill="#7cbd80")
    draw.polygon([(128,117),(212,74),(212,174),(128,220)],fill="#a2d787")
    draw.polygon([(87,73),(123,55),(167,78),(132,96),(168,116),(166,151),(129,171),(129,132),(87,109)],fill="#203c2e")
    icon.save(art/"icon.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    licenses=art/"licenses"
    licenses.mkdir(exist_ok=True)
    for name in ("minecraft-launcher-lib","pywebview","requests","cryptography","Pillow","certifi","charset_normalizer","idna","urllib3","bottle","pythonnet","clr_loader","cffi","pycparser","proxy_tools","typing_extensions","packaging"):
        dist=metadata.distribution(name)
        for f in dist.files or []:
            if "license" in f.name.lower() or "copying" in f.name.lower():
                path=Path(dist.locate_file(f))
                if path.is_file() and path.stat().st_size<2_000_000:
                    shutil.copyfile(path,licenses/(name+"-"+str(f).replace("/","_").replace("\\","_")))
    shutil.copyfile(Path(sys.base_prefix)/"LICENSE.txt",licenses/"Python-LICENSE.txt")
    command=[sys.executable,"-m","PyInstaller","--noconfirm","--clean","--windowed","--onefile","--name","LumenLauncher","--icon",str(art/"icon.ico"),
        "--collect-all","webview","--collect-all","clr_loader","--collect-all","pythonnet","--hidden-import","webview.platforms.edgechromium",
        "--add-data","ui;ui","--add-data","assets;assets","--add-data","tools/replace.ps1;tools","--add-data",str(licenses)+";licenses",
        "--workpath",str(art/"build"),"--specpath",str(art),"--distpath",str(ROOT/"dist")]
    # PyInstaller resolves relative data paths against the spec directory.
    for i,arg in enumerate(command):
        if i and command[i-1]=="--add-data":
            source,folder=arg.split(";",1)
            command[i]=str(Path(source).resolve())+";"+folder
    subprocess.run(command+[str(ROOT/"launcher.py")],check=True)
    print("Built Lumen Launcher "+VERSION)

if __name__=="__main__":
    main()

