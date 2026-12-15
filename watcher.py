"""Gözətçi: Manieró postlarını DƏQİQ vaxtında dərc edir və yeni şərhləri xəbər verir (kompüter lazım deyil).
GitHub-un "schedule" funksiyası gecikir/atlayır, ona görə bu proses ~5.6 saat oyaq qalır, hər dəqiqə növbəyə baxır,
sonda özünü yenidən işə salır. Zəncir qırılsa, watcher.yml-dakı ehtiyat cron onu yenidən başladır."""
import json, os, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

import state

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = Path(__file__).resolve().parent
RUN_FOR = float(os.environ.get("WATCH_HOURS", "5.6")) * 3600
RETRY_AFTER = 15 * 60
MAX_TRIES = 4
COMMENTS_EVERY = 60 * 60


def sh(*cmd):
    return subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace")


def log(msg):
    print(f"{datetime.now(timezone.utc):%H:%M:%S} {msg}", flush=True)


def due_ids():
    qf = HERE / "queue.json"
    if not qf.exists():
        return []
    q = state.apply("ig", json.loads(qf.read_text(encoding="utf-8")))
    now = datetime.now(timezone.utc)
    return [i["id"] for i in q if not i.get("done") and datetime.fromisoformat(i["at_baku"]) <= now]


def sync_push():
    sh("git", "checkout", "--", "queue.json")
    sh("git", "add", "state")
    if sh("git", "diff", "--cached", "--quiet").returncode == 0:
        return
    sh("git", "commit", "-q", "-m", f"gözətçi: vəziyyət {datetime.now(timezone.utc):%F %H:%M}")
    for _ in range(5):
        sh("git", "pull", "-q", "--rebase")
        if sh("git", "push", "-q").returncode == 0:
            return
        time.sleep(5)
    log("XƏTA: push alınmadı")


def main():
    if not os.environ.get("IG_TOKEN", "").strip():
        log("IG_TOKEN hələ qoyulmayıb: gözətçi işləmir (qurulma bitməyib)")
        return
    start = time.time()
    tries, last_try, last_comments, last_beat = {}, {}, 0, 0
    r = sh(sys.executable, "ig.py", "info")
    log("token yoxlaması: " + (r.stdout + r.stderr).strip().replace("\n", " | ")[:300])
    if r.returncode:
        sh(sys.executable, "-c", "import post_queue as p; p.tg('⚠️ Manieró gözətçisi: Instagram tokeni işləmir. Claude-a deyin.')")
    log(f"gözətçi başladı, {RUN_FOR / 3600:.1f} saat")
    while time.time() - start < RUN_FOR:
        sh("git", "pull", "-q", "--rebase")
        ids = due_ids()
        ready = [i for i in ids if tries.get(i, 0) < MAX_TRIES and
                 time.time() - last_try.get(i, 0) > (RETRY_AFTER if tries.get(i) else 0)]
        if ready:
            log(f"vaxtı çatıb: {ready}")
            r = sh(sys.executable, "post_queue.py")
            print((r.stdout + r.stderr)[-1500:], flush=True)
            left = set(due_ids())
            for i in ready:
                if i in left:
                    tries[i] = tries.get(i, 0) + 1
                    last_try[i] = time.time()
            sync_push()
        if time.time() - last_comments > COMMENTS_EVERY:
            r = sh(sys.executable, "post_queue.py", "--serhler")
            log((r.stdout + r.stderr).strip()[-300:])
            last_comments = time.time()
            sync_push()
        if time.time() - last_beat > 1800:
            log("oyaqdır")
            last_beat = time.time()
        time.sleep(60)
    log("vaxt bitdi, növbəti gözətçi işə salınır")
    r = sh("gh", "workflow", "run", "watcher.yml", "-R", os.environ.get("GITHUB_REPOSITORY", ""))
    log(f"yenidən başlatma: {r.returncode} {(r.stdout + r.stderr).strip()[:200]}")


if __name__ == "__main__":
    main()
