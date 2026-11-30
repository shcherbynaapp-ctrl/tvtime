"""Об'єднує XMLTV з кількох сайтів: для кожного каналу лишає джерело з найбільшою кількістю передач,
віддаючи перевагу українським назвам передач."""
import gzip, re, sys, glob
from collections import defaultdict
import xml.etree.ElementTree as ET

out = sys.argv[1]
files = sys.argv[2:]
cyr_uk = re.compile(r"[іїєґІЇЄҐ]")
cyr = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")
foreign = re.compile(r"[ąčęėįšųūžĀāēīņļķģłńśźż]", re.I)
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
    # Литовські, латвійські, польські сайти дають кирилицю впереміш зі своїми жанрами.
    good = {f: ps for f, ps in by_file.items() if share(ps, cyr) >= 0.5 and share(ps, foreign) < 0.2}
    if not good:
        dropped.append(cid)
        continue
    f = max(good, key=lambda f: (share(good[f], cyr_uk) > 0.3, len(good[f])))
    picked[cid] = good[f]

# Канали, які в плейлистах мають інший id, ніж у сайтів програми.
ALIASES = {"1Plus1Marafon.ua@SD": "1Plus1.ua@SD"}
import copy
for alias, src in ALIASES.items():
    if src in picked and alias not in picked:
        picked[alias] = []
        for p in picked[src]:
            q = copy.deepcopy(p)
            q.set("channel", alias)
            picked[alias].append(q)
        ch = copy.deepcopy(channels[src])
        ch.set("id", alias)
        channels[alias] = ch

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
