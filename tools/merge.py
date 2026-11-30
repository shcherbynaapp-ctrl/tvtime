"""Об'єднує XMLTV з кількох сайтів: для кожного каналу лишає джерело з найбільшою кількістю передач,
віддаючи перевагу українським назвам передач."""
import gzip, re, sys, glob
from collections import defaultdict
import xml.etree.ElementTree as ET

out = sys.argv[1]
files = sys.argv[2:]
cyr_uk = re.compile(r"[іїєґІЇЄҐ]")
cyr = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")
# Заглушки замість опису, які сайти віддають англійською.
junk_desc = re.compile(r"^\s*(no description( available)?|n/?a|-)\s*$", re.I)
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

def share(ps, rx):
    return sum(1 for p in ps if rx.search(p.findtext("title") or "")) / max(len(ps), 1)

# Для кожного каналу лишаємо тільки джерела з назвами передач кирилицею:
# інакше, наприклад, 1+1 International отримує словенський розклад.
picked = {}
dropped = []
for cid, by_file in progs.items():
    good = {f: ps for f, ps in by_file.items() if share(ps, cyr) >= 0.5}
    if not good:
        dropped.append(cid)
        continue
    f = max(good, key=lambda f: (share(good[f], cyr_uk) > 0.3, len(good[f])))
    picked[cid] = good[f]

tv = ET.Element("tv", {"generator-info-name": "efir-tvtime"})
for cid, ch in channels.items():
    if cid in picked:
        tv.append(ch)
chosen = 0
for cid, ps in picked.items():
    for p in ps:
        for d in p.findall("desc"):
            if junk_desc.match(d.text or ""):
                p.remove(d)
        tv.append(p)
    chosen += 1
if dropped:
    print("dropped (no Cyrillic titles):", ", ".join(sorted(dropped)))
data = ET.tostring(tv, encoding="utf-8", xml_declaration=True)
with gzip.open(out, "wb") as g:
    g.write(data)
print("merged channels:", chosen)
