#!/usr/bin/env python3
"""Огляд джерел трансляцій: публічні плейлисти, сайти мовників, YouTube-ефіри.

Запускається в GitHub Actions (сервери США/Європи), тобто «не з Узбекистану».
Пише в survey-out/:
  report.md        зведення
  streams.json     перевірка кожного потоку з плейлистів
  sites.json       що знайдено на сайтах мовників (m3u8, iframe, youtube)
  youtube.json     прямі ефіри YouTube з пошуку
  working.m3u      усі потоки, що відтворюються звідси
Лише стандартна бібліотека + yt-dlp (для YouTube, необов'язково).
"""
import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

OUT = "survey-out"
RAW = "https://raw.githubusercontent.com"
UA = ("Mozilla/5.0 (Linux; Android 12; Android TV) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
ATTR = re.compile(r'([\w-]+)="([^"]*)"')

# (мітка, URL плейлиста, фільтр group-title або None)
PLAYLISTS = [
    ("iptv-org: Узбекистан", RAW + "/iptv-org/iptv/master/streams/uz.m3u", None),
    ("iptv-org: мова узбецька", RAW + "/iptv-org/iptv/gh-pages/languages/uzb.m3u", None),
    ("iptv-org: мова російська", RAW + "/iptv-org/iptv/gh-pages/languages/rus.m3u", None),
    ("iptv-org: Казахстан", RAW + "/iptv-org/iptv/master/streams/kz.m3u", None),
    ("iptv-org: Киргизстан", RAW + "/iptv-org/iptv/master/streams/kg.m3u", None),
    ("iptv-org: Таджикистан", RAW + "/iptv-org/iptv/master/streams/tj.m3u", None),
    ("iptv-org: Туркменістан", RAW + "/iptv-org/iptv/master/streams/tm.m3u", None),
    ("iptv-org: Азербайджан", RAW + "/iptv-org/iptv/master/streams/az.m3u", None),
    ("iptv-org: Україна", RAW + "/iptv-org/iptv/master/streams/ua.m3u", None),
    ("iptv-org: мова українська", RAW + "/iptv-org/iptv/gh-pages/languages/ukr.m3u", None),
    ("Free-TV/IPTV", RAW + "/Free-TV/IPTV/master/playlist.m3u8",
     re.compile(r"uzbek|russia|ukrain|kazakh|kyrgyz|tajik|belarus", re.I)),
]

# Офіційні сайти мовників: шукаємо в HTML потоки, плеєри, YouTube.
SITES = [
    "https://mtrk.uz/uz/live", "https://mtrk.uz/ru/live", "https://mtrk.uz",
    "https://uzreport.news/live", "https://uzreport.news",
    "https://sevimli.tv", "https://sevimlitv.uz", "https://zortv.uz", "https://www.zortv.uz",
    "https://milliytv.uz", "https://my5.tv", "https://www.my5.tv", "https://biztv.uz",
    "https://tv.uz", "https://itv.uz", "https://cinerama.uz", "https://allplay.uz",
    "https://sporttv.uz", "https://futboltv.uz", "https://yoshlar.uz", "https://kun.uz",
    "https://dunyo.uz", "https://navo.uz", "https://bolajon.uz", "https://toshkent.tv",
    "https://ozbekiston.uz", "https://mahalla.tv", "https://aqlvoy.uz", "https://uzbekistan24.uz",
    "https://uz24.uz", "https://www.uzbekistan24.uz", "https://setanta.uz", "https://lux.tv",
    "https://ltv.uz", "https://renessans.tv", "https://nurtv.uz", "https://mening.uz",
]

YT_QUERIES = [
    "o'zbekiston tv jonli efir", "jonli efir telekanal", "uzbekistan tv live",
    "узбекистан тв прямой эфир", "Sevimli TV jonli", "Zo'r TV jonli", "Milliy TV jonli",
    "MY5 jonli efir", "Uzbekistan 24 live", "Yoshlar TV jonli", "Dunyo bo'ylab jonli",
    "Toshkent TV jonli", "Sport TV uz jonli", "Bolajon TV jonli", "Navo TV jonli",
    "Renessans TV jonli", "Mahalla TV jonli", "Aqlvoy jonli", "Kinoteatr TV jonli",
    "Madaniyat va marifat jonli", "Uzreport TV live", "UzA TV", "Bilim va ilm jonli",
    "Sevimli serial live", "o'zbek kino 24/7 live", "o'zbek musiqa 24/7 live",
    "Russian news live 24/7", "прямой эфир телеканал круглосуточно", "Настоящее время прямой эфир",
    "Euronews по-русски live", "RTVI прямой эфир", "Хабар 24 прямой эфир", "Kazakhstan TV live",
]


def get(url, timeout=20, ua=UA, ref=None, limit=None):
    h = {"User-Agent": ua}
    if ref:
        h["Referer"] = ref
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit) if limit else r.read()
        return r.status, r.geturl(), data


def parse_m3u(text):
    info = ua = ref = None
    for raw in text.splitlines():
        l = raw.strip()
        if l.upper().startswith("#EXTINF"):
            info, ua, ref = l, None, None
        elif l.lower().startswith("#extvlcopt:http-user-agent="):
            ua = l.split("=", 1)[1].strip() or None
        elif l.lower().startswith("#extvlcopt:http-referrer="):
            ref = l.split("=", 1)[1].strip() or None
        elif not l or l.startswith("#"):
            continue
        elif info and l.startswith(("http://", "https://")):
            q = info.rfind('"')
            head = info[: q + 1] if q >= 0 else info.split(",")[0]
            title = (info[q + 1:] if q >= 0 else info).split(",", 1)[-1].strip()
            a = {k.lower(): v for k, v in ATTR.findall(head)}
            yield dict(id=a.get("tvg-id", ""), group=a.get("group-title", ""), name=title,
                       url=l, ua=ua or a.get("http-user-agent"), ref=ref or a.get("http-referrer"))
            info = ua = ref = None


def check(s):
    """Плейлист → варіант → перший сегмент. Повертає (ok, причина)."""
    ua, ref = s.get("ua") or UA, s.get("ref")
    url = s["url"]
    try:
        for _ in range(3):
            st, final, body = get(url, 15, ua, ref, 400000)
            if "/blocked" in final:
                return False, "геоблок (заглушка)"
            txt = body.decode("utf-8", "replace")
            if "#EXTM3U" not in txt[:200]:
                if body[:1] == b"G" or b"ftyp" in body[:16]:
                    return True, "прямий TS/MP4"
                return False, "не HLS"
            lines = [x.strip() for x in txt.splitlines() if x.strip() and not x.startswith("#")]
            if not lines:
                return False, "порожній плейлист"
            nxt = urllib.parse.urljoin(final, lines[0] if "#EXT-X-STREAM-INF" in txt else lines[-1])
            if "#EXT-X-STREAM-INF" in txt:
                url = nxt
                continue
            st, f2, seg = get(nxt, 15, ua, ref, 65536)
            if "/blocked" in f2:
                return False, "геоблок (заглушка)"
            return (len(seg) > 1000), f"сегмент {len(seg)} Б"
        return False, "забагато вкладених плейлистів"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception as e:
        return False, type(e).__name__ + ": " + str(e)[:60]


def survey_playlists():
    seen, items = set(), []
    for label, url, flt in PLAYLISTS:
        try:
            _, _, b = get(url, 60)
        except Exception as e:
            print("!", label, e)
            continue
        n = 0
        for s in parse_m3u(b.decode("utf-8", "replace")):
            if flt and not flt.search(s["group"] + " " + s["name"]):
                continue
            if s["url"] in seen:
                continue
            seen.add(s["url"])
            s["source"] = label
            items.append(s)
            n += 1
        print(label, n)
    with cf.ThreadPoolExecutor(48) as ex:
        for s, (ok, why) in zip(items, ex.map(check, items)):
            s["ok"], s["why"] = ok, why
    return items


def survey_sites():
    res = []
    pat_m3u8 = re.compile(r'https?:[^"\'\s<>]+?\.m3u8[^"\'\s<>]*')
    pat_iframe = re.compile(r'<iframe[^>]+src=["\']([^"\']+)', re.I)
    pat_yt = re.compile(r'(?:youtube\.com/(?:embed/|channel/|@)|youtu\.be/)[\w\-@.]+')

    def one(u):
        r = dict(url=u)
        try:
            st, final, b = get(u, 20, limit=3_000_000)
            t = b.decode("utf-8", "replace").replace("\\/", "/")
            r.update(http=st, final=final, m3u8=sorted(set(pat_m3u8.findall(t)))[:20],
                     iframes=sorted(set(pat_iframe.findall(t)))[:20],
                     youtube=sorted(set(pat_yt.findall(t)))[:20])
        except urllib.error.HTTPError as e:
            r["http"] = e.code
        except Exception as e:
            r["error"] = type(e).__name__ + ": " + str(e)[:80]
        return r

    with cf.ThreadPoolExecutor(16) as ex:
        res = list(ex.map(one, SITES))
    # перевірити знайдені m3u8
    found = [dict(url=m, name=r["url"], id="", source="site") for r in res for m in r.get("m3u8", [])]
    with cf.ThreadPoolExecutor(16) as ex:
        for s, (ok, why) in zip(found, ex.map(check, found)):
            s["ok"], s["why"] = ok, why
    return res, found


def survey_youtube():
    try:
        subprocess.run(["yt-dlp", "--version"], check=True, capture_output=True)
    except Exception:
        return [{"error": "yt-dlp відсутній"}]
    out = {}
    for q in YT_QUERIES:
        # sp=EgJAAQ%3D%3D — фільтр «Прямі трансляції»
        url = "https://www.youtube.com/results?sp=EgJAAQ%253D%253D&search_query=" + urllib.parse.quote(q)
        p = subprocess.run(["yt-dlp", "--flat-playlist", "-J", "--playlist-end", "25", url],
                           capture_output=True, text=True, timeout=120)
        if p.returncode:
            out.setdefault("_errors", []).append(q + ": " + p.stderr[-300:])
            continue
        for e in json.loads(p.stdout).get("entries", []):
            vid = e.get("id")
            if not vid or vid in out:
                continue
            out[vid] = dict(video=vid, title=e.get("title"), channel=e.get("channel"),
                            channel_id=e.get("channel_id"), channel_url=e.get("channel_url"),
                            live=e.get("live_status"), viewers=e.get("concurrent_view_count"),
                            query=q)
        time.sleep(1)
    errs = out.pop("_errors", [])
    vids = list(out.values())
    # чи відтворюється канал через /channel/<id>/live
    chans = {}
    for v in vids:
        if v.get("channel_id"):
            chans.setdefault(v["channel_id"], v)
    for cid, v in list(chans.items())[:120]:
        p = subprocess.run(["yt-dlp", "-J", "--no-warnings", "--skip-download",
                            f"https://www.youtube.com/channel/{cid}/live"],
                           capture_output=True, text=True, timeout=90)
        if p.returncode == 0:
            j = json.loads(p.stdout)
            v["channel_live"] = dict(id=j.get("id"), live=j.get("live_status"), title=j.get("title"),
                                     started=j.get("release_timestamp"),
                                     countries_blocked=j.get("blocked_countries"))
        else:
            v["channel_live"] = dict(error=p.stderr.strip().splitlines()[-1][:200] if p.stderr else "?")
    return dict(videos=vids, errors=errs)


def main():
    os.makedirs(OUT, exist_ok=True)
    streams = survey_playlists()
    json.dump(streams, open(f"{OUT}/streams.json", "w"), ensure_ascii=False, indent=1)
    sites, site_streams = survey_sites()
    json.dump(dict(sites=sites, streams=site_streams), open(f"{OUT}/sites.json", "w"),
              ensure_ascii=False, indent=1)
    yt = survey_youtube()
    json.dump(yt, open(f"{OUT}/youtube.json", "w"), ensure_ascii=False, indent=1)

    with open(f"{OUT}/working.m3u", "w") as f:
        f.write("#EXTM3U\n")
        for s in streams + site_streams:
            if s["ok"]:
                f.write(f'#EXTINF:-1 tvg-id="{s["id"]}" group-title="{s.get("source","")}",{s["name"]}\n')
                if s.get("ua"):
                    f.write(f'#EXTVLCOPT:http-user-agent={s["ua"]}\n')
                if s.get("ref"):
                    f.write(f'#EXTVLCOPT:http-referrer={s["ref"]}\n')
                f.write(s["url"] + "\n")

    from collections import Counter
    lines = ["# Огляд джерел", "", "| Джерело | Потоків | Працює |", "|---|---|---|"]
    tot, ok = Counter(), Counter()
    for s in streams:
        tot[s["source"]] += 1
        ok[s["source"]] += s["ok"]
    for k in tot:
        lines.append(f"| {k} | {tot[k]} | {ok[k]} |")
    lines += ["", "## Причини відмов", ""]
    why = Counter(re.sub(r"\d+ Б", "", s["why"]) for s in streams if not s["ok"])
    lines += [f"- {k}: {v}" for k, v in why.most_common(15)]
    open(f"{OUT}/report.md", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
