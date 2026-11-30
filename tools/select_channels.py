"""Збирає список українських каналів з усіх сайтів iptv-org/epg в один ua.channels.xml.

Використання: python3 select_channels.py <шлях до epg/sites> <вихідний файл>
Беремо канали, чий xmltv_id закінчується на .ua (з можливим @feed), не більше 2 сайтів на канал.
"""
import glob, os, re, sys, xml.etree.ElementTree as ET
from collections import defaultdict

sites_dir, out_path = sys.argv[1], sys.argv[2]
ua = re.compile(r"\.ua(@.*)?$", re.I)
per_channel = defaultdict(list)
for path in sorted(glob.glob(os.path.join(sites_dir, "*", "*.channels.xml"))):
    try:
        root = ET.parse(path).getroot()
    except Exception as e:
        print("skip", path, e)
        continue
    for ch in root.iter("channel"):
        xid = ch.get("xmltv_id") or ""
        if ua.search(xid) and ch.get("site") and ch.get("site_id"):
            per_channel[xid.split("@")[0].lower()].append(ch)

root = ET.Element("channels")
sites = defaultdict(int)
for key, items in sorted(per_channel.items()):
    seen = set()
    for ch in items:
        if ch.get("site") in seen:
            continue
        seen.add(ch.get("site"))
        root.append(ch)
        sites[ch.get("site")] += 1
        if len(seen) >= 2:
            break
ET.ElementTree(root).write(out_path, encoding="utf-8", xml_declaration=True)
print(f"channels: {len(per_channel)}, entries: {len(root)}")
for s, n in sorted(sites.items(), key=lambda x: -x[1]):
    print(f"  {s}: {n}")
