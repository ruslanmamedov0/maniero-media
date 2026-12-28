"""Manieró Instagram aləti (Meta Graph API, sistem istifadəçisi tokeni).

Həm kompüterdə (əmr sətri), həm də GitHub Actions-da (post_queue.py) işləyir.
Token: mühit dəyişəni IG_TOKEN və ya ../.secrets/ig_token.txt (heç vaxt çap edilmir).

Əmrlər:
  python ig.py info                          hesab, izləyici sayı, gündəlik dərc limiti
  python ig.py media [N]                     son N post (default 12)
  python ig.py insights [GÜN]                hesab statistikası, son GÜN gün (default 7)
  python ig.py media-insights <media_id>     bir postun statistikası
  python ig.py comments [N]                  son N postun şərhləri, cavabsızlar işarələnir
  python ig.py reply <comment_id> "mətn"     şərhə cavab (yalnız istifadəçinin "hə"si ilə)
  python ig.py hide <comment_id> [--un]      şərhi gizlət / göstər
  python ig.py upload <fayl> [...]           faylı ictimai linkə yüklə (GitHub Release "media")
  python ig.py post <növbə_id> [--yoxla]     növbədəki elementi İNDİ dərc et (--yoxla: konteyner qur, dərc etmə)
  python ig.py queue                         növbənin vəziyyəti

Dərc növləri: image, carousel (2–20 şəkil/video), reel, story (şəkil və ya video).
API-də olmayanlar: arxivləşdirmə, bio/profil şəkli, mətnin sonradan dəyişdirilməsi, planlaşdırma (ona görə növbə var).
"""
import json, os, subprocess, sys, time
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = Path(__file__).resolve().parent
REPO = "ruslanmamedov0/maniero-media"
RELEASE = "media"
PUBLIC = f"https://github.com/{REPO}/releases/download/{RELEASE}"
V = "v21.0"
G = f"https://graph.facebook.com/{V}"
IG_ID = os.environ.get("IG_ID", "17841450623519772")  # @manierodesign
VIDEO_EXT = (".mp4", ".mov")
# Hər postda (Ruslan, 2026-12-28): Lumion və SketchUp birinci şəkildə tag olunur, məkan "Baku, Azerbaijan".
# Elementdə "tags": [] və ya "location_id": "" yazılsa, həmin post üçün söndürülür.
TAGS = ["lumionofficial", "sketchup_official"]
LOCATION_ID = "107813172585534"


def _token():
    t = os.environ.get("IG_TOKEN")
    if not t:
        f = HERE.parent / ".secrets" / "ig_token.txt"
        if not f.exists():
            raise SystemExit(f"Token yoxdur: {f} faylını yaradın (bax README).")
        t = f.read_text(encoding="utf-8")
    return t.strip().lstrip("﻿")


TOKEN = None


def api(method, path, **params):
    global TOKEN
    TOKEN = TOKEN or _token()
    params["access_token"] = TOKEN
    r = requests.request(method, f"{G}/{path}", params=params if method == "GET" else None,
                         data=params if method != "GET" else None, timeout=60)
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"API {r.status_code} ({path}): {r.text[:200]}")
    if not r.ok or "error" in j:
        e = j.get("error", {})
        raise RuntimeError(f"API {r.status_code} ({path.split('?')[0]}): {e.get('message', j)}")
    return j


def url_of(name):
    return name if name.startswith("http") else f"{PUBLIC}/{name}"


def is_video(name):
    return name.lower().split("?")[0].endswith(VIDEO_EXT)


# ---------- reading ----------
def info():
    a = api("GET", IG_ID, fields="id,username,name,followers_count,follows_count,media_count")
    lim = api("GET", f"{IG_ID}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    return a, lim


def media(n=12):
    return api("GET", f"{IG_ID}/media", limit=n,
               fields="id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count").get("data", [])


def insights(days=7):
    until = int(time.time()); since = until - days * 86400
    out = {}
    for m in ("reach", "views", "accounts_engaged", "total_interactions", "likes", "comments", "shares",
              "saves", "profile_links_taps", "follows_and_unfollows"):
        try:
            d = api("GET", f"{IG_ID}/insights", metric=m, period="day", metric_type="total_value",
                    since=since, until=until).get("data", [])
            if not d:
                out[m] = None
            elif "total_value" in d[0]:
                out[m] = d[0]["total_value"].get("value")
            else:  # bəzi metriklər gündəlik siyahı qaytarır: cəmləyirik
                out[m] = sum(v.get("value", 0) for v in d[0].get("values", []) if isinstance(v.get("value"), (int, float)))
            if m == "follows_and_unfollows" and d and "total_value" in d[0]:
                out[m] = {b["dimension_values"][0]: b["value"] for b in
                          d[0]["total_value"].get("breakdowns", [{}])[0].get("results", [])} or out[m]
        except RuntimeError as e:
            out[m] = f"— ({str(e)[:60]})"
    return out


def media_insights(mid):
    mt = api("GET", mid, fields="media_product_type,media_type")
    metrics = ["reach", "views", "likes", "comments", "shares", "saved", "total_interactions"]
    if mt.get("media_product_type") == "STORY":
        metrics = ["reach", "views", "replies", "navigation", "shares", "total_interactions"]
    res = {}
    for m in metrics:
        try:
            d = api("GET", f"{mid}/insights", metric=m).get("data", [])
            res[m] = d[0]["values"][0]["value"] if d and d[0].get("values") else (d[0].get("total_value", {}).get("value") if d else None)
        except RuntimeError as e:
            res[m] = f"— ({str(e)[:50]})"
    return res


def comments(n=10):
    me = api("GET", IG_ID, fields="username")["username"]
    out = []
    for m in media(n):
        if not m.get("comments_count"):
            continue
        cs = api("GET", f"{m['id']}/comments", fields="id,text,username,timestamp,hidden,replies{username,text}", limit=50).get("data", [])
        for c in cs:
            answered = any(r.get("username") == me for r in c.get("replies", {}).get("data", []))
            out.append(dict(post=(m.get("caption") or "").split("\n")[0][:40], permalink=m["permalink"], id=c["id"],
                            user=c.get("username"), text=c.get("text"), time=c.get("timestamp"),
                            hidden=c.get("hidden"), answered=answered or c.get("username") == me))
    return out


# ---------- writing ----------
def reply(cid, text):
    return api("POST", f"{cid}/replies", message=text)


def hide(cid, on=True):
    return api("POST", cid, hide="true" if on else "false")


def _wait(cid, minutes=15):
    for _ in range(minutes * 6):
        s = api("GET", cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            return
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"emal xətası: {s.get('status')}")
        time.sleep(10)
    raise RuntimeError(f"emal {minutes} dəqiqədə bitmədi")


def _tags(item, video=False):
    """user_tags parametri: şəkildə aşağı sağda alt-alta, videoda koordinatsız."""
    u = item.get("tags", TAGS)
    if not u:
        return {}
    return {"user_tags": json.dumps([dict(username=n) if video else dict(username=n, x=0.75, y=round(0.93 - 0.07 * i, 2))
                                     for i, n in enumerate(u)])}


def _place(item):
    loc = item.get("location_id", LOCATION_ID)
    return {"location_id": loc} if loc else {}


def _child(name, extra=None):
    p = dict(is_carousel_item="true", **(extra or {}))
    if is_video(name):
        p.update(media_type="VIDEO", video_url=url_of(name))
    else:
        p.update(image_url=url_of(name))
    c = api("POST", f"{IG_ID}/media", **p)["id"]
    _wait(c)
    return c


def build(item):
    """Konteyner qurur, emalı gözləyir, konteyner id qaytarır (hələ dərc etmir)."""
    t, files, cap = item["type"], item["media"], item.get("caption", "")
    if t == "image":
        c = api("POST", f"{IG_ID}/media", image_url=url_of(files[0]), caption=cap, **_tags(item), **_place(item))["id"]
    elif t == "carousel":
        if not 2 <= len(files) <= 20:
            raise RuntimeError(f"karuseldə 2–20 element olmalıdır, burada {len(files)}")
        kids = [_child(f, _tags(item, is_video(f)) if n == 0 else None) for n, f in enumerate(files)]
        c = api("POST", f"{IG_ID}/media", media_type="CAROUSEL", children=",".join(kids), caption=cap, **_place(item))["id"]
    elif t == "reel":
        p = dict(media_type="REELS", video_url=url_of(files[0]), caption=cap, share_to_feed="true", **_tags(item, True), **_place(item))
        if item.get("cover"):
            p["cover_url"] = url_of(item["cover"])
        elif item.get("thumb_offset") is not None:
            p["thumb_offset"] = str(item["thumb_offset"])
        c = api("POST", f"{IG_ID}/media", **p)["id"]
    elif t == "story":
        f = files[0]
        p = dict(media_type="STORIES", **({"video_url": url_of(f)} if is_video(f) else {"image_url": url_of(f)}))
        c = api("POST", f"{IG_ID}/media", **p)["id"]
    else:
        raise RuntimeError(f"naməlum növ: {t}")
    _wait(c)
    return c


def already_posted(item):
    """İkiqat dərcin qarşısı: son postlarda eyni birinci sətir varsa, linki qaytarır (story-də yoxlanmır)."""
    if item["type"] == "story" or not item.get("caption"):
        return None
    first = item["caption"].split("\n")[0].strip()
    for m in media(10):
        if item.get("repost_of") and m.get("permalink") == item["repost_of"]:
            continue  # arxivlənib qəsdən təkrar paylaşılan postun köhnə nüsxəsi
        if (m.get("caption") or "").split("\n")[0].strip() == first:
            return m.get("permalink") or "?"
    return None


def publish(item, dry=False):
    link = already_posted(item)
    if link:
        return link, "artıq dərc olunub"
    c = build(item)
    if dry:
        return None, f"yoxlama OK: konteyner hazırdır ({item['type']}, {len(item['media'])} fayl), dərc edilmədi"
    m = api("POST", f"{IG_ID}/media_publish", creation_id=c)
    link = None
    try:
        link = api("GET", m["id"], fields="permalink").get("permalink")
    except RuntimeError:
        pass
    return link or m["id"], "dərc edildi"


# ---------- files ----------
def upload(paths):
    """Faylları ictimai GitHub Release-ə yükləyir. Eyni adlı fayl varsa, üzərinə yazmır."""
    view = subprocess.run(["gh", "release", "view", RELEASE, "-R", REPO, "--json", "assets"],
                          capture_output=True, text=True, encoding="utf-8")
    if view.returncode:
        subprocess.run(["gh", "release", "create", RELEASE, "-R", REPO, "-t", "media",
                        "-n", "Instagram üçün ictimai fayllar"], check=True)
        have = set()
    else:
        have = {x["name"] for x in json.loads(view.stdout)["assets"]}
    todo = [p for p in paths if Path(p).name not in have]
    if todo:
        subprocess.run(["gh", "release", "upload", RELEASE, *todo, "-R", REPO], check=True)
    return [f"{PUBLIC}/{Path(p).name}" for p in paths], [Path(p).name for p in paths if Path(p).name in have]


def load_queue():
    import state
    q = json.loads((HERE / "queue.json").read_text(encoding="utf-8"))
    return state.apply("ig", q)


# ---------- CLI ----------
def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return
    cmd = a[0]
    if cmd == "info":
        acc, lim = info()
        print(f"@{acc['username']} · izləyici {acc.get('followers_count')} · post {acc.get('media_count')}")
        print(f"dərc limiti (24 saat): {lim.get('quota_usage')} / {lim.get('config', {}).get('quota_total')}")
    elif cmd == "media":
        for m in media(int(a[1]) if len(a) > 1 else 12):
            print(f"{m['timestamp'][:16]} {m.get('media_product_type','')}/{m['media_type']:<14} ♥{m.get('like_count','?')} 💬{m.get('comments_count','?')}  {(m.get('caption') or '').split(chr(10))[0][:50]}  {m['permalink']}  id={m['id']}")
    elif cmd == "insights":
        print(json.dumps(insights(int(a[1]) if len(a) > 1 else 7), ensure_ascii=False, indent=1))
    elif cmd == "media-insights":
        print(json.dumps(media_insights(a[1]), ensure_ascii=False, indent=1))
    elif cmd == "comments":
        for c in comments(int(a[1]) if len(a) > 1 else 10):
            flag = "✓" if c["answered"] else "• CAVABSIZ"
            print(f"{c['time'][:16]} {flag} @{c['user']}: {c['text']}  [{c['post']}] id={c['id']}{' (gizli)' if c['hidden'] else ''}")
    elif cmd == "reply":
        print(reply(a[1], a[2]))
    elif cmd == "hide":
        print(hide(a[1], "--un" not in a))
    elif cmd == "upload":
        urls, skipped = upload(a[1:])
        print("\n".join(urls))
        if skipped:
            print("artıq var idi (dəyişdirilmədi):", ", ".join(skipped))
    elif cmd == "queue":
        for i in load_queue():
            print(f"{i['at_baku']}  {i['type']:<8} {i['id']:<28} {'✓ ' + str(i['done']) if i.get('done') else 'gözləyir'}")
    elif cmd == "post":
        import state
        q = load_queue()
        item = next((i for i in q if i["id"] == a[1]), None)
        if not item:
            raise SystemExit(f"növbədə yoxdur: {a[1]}")
        if item.get("done"):
            raise SystemExit(f"artıq dərc olunub: {item['done']}")
        link, note = publish(item, dry="--yoxla" in a)
        print(note, link or "")
        if "--yoxla" not in a:
            item["done"] = f"{time.strftime('%Y-%m-%d %H:%M', time.gmtime())} UTC {link} (əl ilə)"
            state.save("ig", q)
            print("vəziyyət yazıldı: state/ — commit və push edin")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
