"""Збирає список українських каналів з усіх сайтів iptv-org/epg в один ua.channels.xml.

Використання: python3 select_channels.py <epg/sites> <вихідний файл> [channels.json з API iptv-org]

1. Беремо канали, чий xmltv_id закінчується на .ua.
2. Якщо передано channels.json, додатково шукаємо українські канали за назвою
   (зокрема альтернативними назвами) на сайтах, де xmltv_id не вказано або інший.
3. Для кожного каналу до 3 сайтів; першими йдуть сайти з українською мовою.
"""
import glob, json, os, re, sys, xml.etree.ElementTree as ET
from collections import defaultdict

sites_dir, out_path = sys.argv[1], sys.argv[2]
api_path = sys.argv[3] if len(sys.argv) > 3 else None
ua = re.compile(r"\.ua(@.*)?$", re.I)

def norm(name: str) -> str:
    n = name.lower()
    n = re.sub(r"\b(hd|fhd|uhd|sd|4k|tv|тб|тв|channel|канал|телеканал)\b", "", n)
    return re.sub(r"[^\w]", "", n)

# Українські канали з API: нормалізована назва -> id
by_name = {}
if api_path and os.path.exists(api_path):
    for ch in json.load(open(api_path, encoding="utf-8")):
        if ch.get("country") != "UA" or ch.get("closed"):
            continue
        for n in [ch.get("name") or ""] + (ch.get("alt_names") or []):
            k = norm(n)
            if len(k) >= 3:
                by_name.setdefault(k, ch["id"])

per_channel = defaultdict(list)
matched_by_name = 0
for path in sorted(glob.glob(os.path.join(sites_dir, "*", "*.channels.xml"))):
    try:
        root = ET.parse(path).getroot()
    except Exception as e:
        print("skip", path, e)
        continue
    for ch in root.iter("channel"):
        if not (ch.get("site") and ch.get("site_id")):
            continue
        xid = ch.get("xmltv_id") or ""
        if ua.search(xid):
            per_channel[xid.split("@")[0].lower()].append(ch)
            continue
        if by_name and ch.get("lang") in ("uk", "ru", "en", None):
            cid = by_name.get(norm(ch.text or ""))
            if cid:
                ch.set("xmltv_id", cid)
                per_channel[cid.lower()].append(ch)
                matched_by_name += 1

def rank(ch):
    return {"uk": 0, "ru": 2}.get(ch.get("lang"), 1)

root = ET.Element("channels")
sites = defaultdict(int)
for key, items in sorted(per_channel.items()):
    seen = set()
    for ch in sorted(items, key=rank):
        if ch.get("site") in seen:
            continue
        seen.add(ch.get("site"))
        root.append(ch)
        sites[ch.get("site")] += 1
        if len(seen) >= 3:
            break
ET.ElementTree(root).write(out_path, encoding="utf-8", xml_declaration=True)
print(f"channels: {len(per_channel)}, entries: {len(root)}, matched by name: {matched_by_name}")
for s, n in sorted(sites.items(), key=lambda x: -x[1]):
    print(f"  {s}: {n}")
