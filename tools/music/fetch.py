"""The samples of VSCO 2 CE (CC0) that a wind band needs."""
import json, urllib.request, urllib.parse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
D = ["Brass/F Horn/stac", "Brass/F Horn/sus", "Brass/Tenor Trombone/stac", "Brass/Tenor Trombone/sus", "Brass/Trumpet/stac", "Brass/Trumpet/sus", "Brass/Trumpet/susvib", "Brass/Tuba/stac", "Brass/Tuba/sus",
     "Woodwinds/Clarinet/stac", "Woodwinds/Clarinet/susLong", "Woodwinds/Flute/stac", "Woodwinds/Flute/susNV", "Woodwinds/Flute/susvib", "Woodwinds/Piccolo/Stac", "Woodwinds/Piccolo/Sus", "Woodwinds/Bassoon/stac", "Woodwinds/Bassoon/sus",
     "Percussion/Glock", "Percussion/Timpani", "VSCO 1 Percussion/drums/bass", "VSCO 1 Percussion/drums/snare/drum1", "VSCO 1 Percussion/drums/snare/drum2", "VSCO 1 Percussion/drums/snare/drum3_marching", "VSCO 1 Percussion/varMetal/Cymbals/clash", "VSCO 1 Percussion/varMetal/Cymbals/susp"]
t = [e for e in json.load(open("tree.json"))["tree"] if e["type"] == "blob" and (e["path"].rsplit("/", 1)[0] in D and e["path"].endswith(".wav") or e["path"] == "LICENSE" or e["path"].endswith(".sfz") and any(w in e["path"] for w in ("Trumpet", "Horn", "Tromb", "Tuba", "Clar", "Flute", "Picc", "Bassoon")))]
def get(e):
    p = Path("vsco") / e["path"]
    if p.exists() and p.stat().st_size == e["size"]: return
    p.parent.mkdir(parents=True, exist_ok=True)
    for k in range(4):
        try: p.write_bytes(urllib.request.urlopen("https://raw.githubusercontent.com/sgossner/VSCO-2-CE/master/" + urllib.parse.quote(e["path"]), timeout=60).read()); return
        except Exception as x: err = x
    print("failed", e["path"], err)
print(len(t), sum(e["size"] for e in t) / 1e6, "MB", flush=True)
with ThreadPoolExecutor(12) as x: list(x.map(get, t))
print("done")
