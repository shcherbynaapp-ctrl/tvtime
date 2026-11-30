"""Об'єднує XMLTV з кількох сайтів: для кожного каналу лишає джерело з найбільшою кількістю передач,
віддаючи перевагу українським назвам передач."""
import gzip, re, sys, glob
from collections import defaultdict
import xml.etree.ElementTree as ET

out = sys.argv[1]
files = sys.argv[2:]
cyr_uk = re.compile(r"[іїєґІЇЄҐ]")
channels = {}
progs = defaultdict(lambda: defaultdict(list))  # channel -> file -> [elements]
for f in files:
    try:
        root = ET.parse(f).getroot()
    except Exception as e:
        print("skip", f, e)
        continue
    for ch in root.findall("channel"):
        channels.setdefault(ch.get("id"), ch)
    for p in root.findall("programme"):
        progs[p.get("channel")][f].append(p)

tv = ET.Element("tv", {"generator-info-name": "efir-tvtime"})
for cid, ch in channels.items():
    if cid in progs:
        tv.append(ch)
chosen = 0
for cid, by_file in progs.items():
    def score(item):
        f, ps = item
        uk = sum(1 for p in ps if cyr_uk.search(p.findtext("title") or ""))
        return (uk > len(ps) * 0.3, len(ps))
    f, ps = max(by_file.items(), key=score)
    for p in ps:
        tv.append(p)
    chosen += 1
data = ET.tostring(tv, encoding="utf-8", xml_declaration=True)
with gzip.open(out, "wb") as g:
    g.write(data)
print("merged channels:", chosen)
