# Manieró: Instagram növbəsi

@manierodesign üçün avtomatik paylaşım. Kompüter sönülü olsa da işləyir (GitHub Actions).

## Necə işləyir
1. Claude postu hazırlayır. İstifadəçi "hə" deyəndən sonra şəkillər ictimai linkə yüklənir:
   `python ig.py upload fayl1.jpg fayl2.jpg`. Fayllar bu reponun `media` Release-inə düşür.
2. Post `queue.json`-a əlavə olunur: vaxt (Bakı), növ, fayllar, mətn və arxivlənəcək köhnə post.
3. `watcher.yml` hər dəqiqə növbəyə baxır, vaxtı çatanda dərc edir. Hər saat yeni şərhləri yoxlayır.
4. Telegram-a mesaj gedir: post linki, sonra "bu köhnə postu arxivləyin" xatırlatması, yeni şərhlər və xətalar.

Dəstəklənən növlər: `image`, `carousel` (2–10 şəkil və ya video), `reel`, `story`.

API ilə edilə bilməyənlər: arxivləşdirmə, bio və profil şəkli, dərcdən sonra mətni dəyişmək, Direct mesajlar.

## Açarlar (Settings → Secrets → Actions)
- `IG_TOKEN`: Meta sistem istifadəçisinin tokeni ("Manieró" biznes portfeli). Kompüterdə `../.secrets/ig_token.txt` faylındadır, repoya düşmür.
- `TG`: Telegram botu `{"token": "...", "chat_id": "..."}`.

## Yoxlama
- Dərc etmədən yoxlamaq: Actions → "Yoxlama (dərc etmədən)" → Run.
- Gözətçini qısa sınamaq: `gh workflow run watcher.yml -f saat=0.05`.

Qayda: hər post yalnız istifadəçinin açıq "hə"sindən sonra növbəyə əlavə olunur.
