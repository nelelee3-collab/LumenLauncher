"""Refresh the bundled typeface and the small set of Lucide interface icons."""
import io
import json
import tarfile
import urllib.request as web
from pathlib import Path
from xml.etree import ElementTree as ET

root=Path(__file__).resolve().parents[1]/"ui"
base="https://raw.githubusercontent.com/google/fonts/main/ofl/inter/"
for url,name in [("Inter%5Bopsz,wght%5D.ttf","inter.ttf"),("OFL.txt","inter-license.txt")]:
    web.urlretrieve(base+url,root/name)
url="https://registry.npmjs.org/lucide-static/-/lucide-static-0.468.0.tgz"
icons="house compass layers-3 server users messages-square sparkles settings play plus search arrow-up-right arrow-right chevron-down check shield-check download image box sun moon x folders hammer rotate-cw user-round log-in panel-top palette message-circle send copy hard-drive archive book-open circle-help menu arrow-left loader-circle external-link globe headphones plug-zap gamepad-2 package mountain star filter link eye lock monitor".split()
with tarfile.open(fileobj=io.BytesIO(web.urlopen(url).read()),mode="r:gz") as tar:
    paths={}
    for name in icons:
        try:
            source = "layers" if name == "layers-3" else name
            svg=tar.extractfile("package/icons/"+source+".svg").read().decode()
        except KeyError:
            continue
        paths[name]=svg[svg.index(">",svg.index("<svg"))+1:svg.index("</svg>")].strip()
    (root/"icons.js").write_text("const ICONS = "+json.dumps(paths)+";\n",encoding="utf-8")
    (root/"lucide-license.txt").write_bytes(tar.extractfile("package/LICENSE").read())

