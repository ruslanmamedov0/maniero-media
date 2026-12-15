"""Növbədə vaxtı çatmış postları dərc edir (GitHub Actions-da, kompüter sönülü olsa da).

queue.json elementi:
  {"id": "2026-12-16_villa", "at_baku": "2026-12-16T20:00:00+04:00", "type": "carousel",
   "media": ["p1_v1.jpg", "p1_s2.jpg"], "caption": "...", "archive_hint": "8 iyun 2025 · https://..."}
Fayllar GitHub Release "media"-dadır (python ig.py upload ...).
Açarlar mühit dəyişənlərində: IG_TOKEN, TG (Telegram: {"token","chat_id"}).

python post_queue.py            vaxtı çatanları dərc et
python post_queue.py --yoxla    növbəti elementin konteynerini qur, dərc etmə
python post_queue.py --serhler  yeni şərhləri yoxla, Telegram-a yaz
"""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import ig
import state

HERE = Path(__file__).resolve().parent
LATE_WARN = timedelta(hours=2)
SEEN = HERE / "state" / "comments_seen.json"


def tg(text):
    try:
        sec = json.loads(os.environ["TG"].strip().lstrip("﻿"))
        requests.post(f"https://api.telegram.org/bot{sec['token']}/sendMessage",
                      data={"chat_id": sec["chat_id"], "text": text, "disable_web_page_preview": "true"}, timeout=30)
    except Exception as e:  # Telegram xətası dərci dayandırmamalıdır
        print("telegram xətası:", e)


def publish_due(dry):
    q = ig.load_queue()
    now = datetime.now(timezone.utc)
    due = [i for i in q if not i.get("done") and datetime.fromisoformat(i["at_baku"]) <= now]
    if dry:
        nxt = [i for i in q if not i.get("done")]
        due = due[:1] or nxt[:1]
    if not due:
        print("vaxtı çatmış post yoxdur")
        return 0
    rc = 0
    try:
        for item in due:
            late = now - datetime.fromisoformat(item["at_baku"])
            if late > LATE_WARN and not dry:
                tg(f"⏰ Manieró: {item['id']} {str(late).split('.')[0]} gecikmə ilə dərc olunur")
            try:
                link, note = ig.publish(item, dry)
            except Exception as e:
                print("XƏTA:", e)
                tg(f"❌ Manieró: {item['id']} alınmadı: {e}")
                rc = 1
                continue
            print(item["id"], note, link)
            if dry:
                tg(f"🧪 Manieró: {item['id']}: {note}")
                continue
            item["done"] = f"{now:%Y-%m-%d %H:%M} UTC {link}"
            msg = f"📸 Manieró: {item['id']} {note}\n{link}"
            if item.get("archive_hint"):
                msg += f"\n\n🗂 İndi bu köhnə postu arxivləyin (⋯ → Arxivlə):\n{item['archive_hint']}"
            tg(msg)
    finally:
        if not dry:
            state.save("ig", q)
    return rc


def check_comments():
    """Son 6 postdakı yeni şərhlər (hesabın özünün yazdıqları xaric) Telegram-a göndərilir."""
    seen = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else None
    cs = ig.comments(6)
    ids = {c["id"] for c in cs}
    if seen is None:  # ilk dəfə: mövcud şərhləri "görülmüş" say, köhnələrə görə mesaj atma
        new = []
    else:
        new = [c for c in cs if c["id"] not in seen and not c["answered"]]
    for c in new:
        tg(f"💬 Manieró, yeni şərh: @{c['user']}: {c['text']}\nPost: {c['post']}\n{c['permalink']}\nid={c['id']}")
    SEEN.parent.mkdir(exist_ok=True)
    SEEN.write_text(json.dumps(sorted(ids | (seen or set()))), encoding="utf-8")
    print(f"şərhlər: {len(cs)}, yeni: {len(new)}")
    return 0


if __name__ == "__main__":
    if "--serhler" in sys.argv:
        sys.exit(check_comments())
    sys.exit(publish_due("--yoxla" in sys.argv))
