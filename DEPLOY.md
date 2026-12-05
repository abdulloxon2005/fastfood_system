# Serverga joylash (Ubuntu/Debian VPS)

## 1. Tayyorgarlik
```bash
sudo apt update && sudo apt install -y python3-venv nginx sqlite3
sudo mkdir -p /srv/fastfood && sudo chown $USER /srv/fastfood
```
Loyiha papkasini (`venv/` papkasisiz) serverga `/srv/fastfood` ga ko'chiring (git, scp yoki rsync).
Mavjud ma'lumotlar kerak bo'lsa, `db.sqlite3` va `media/` papkasini ham ko'chiring.

## 2. O'rnatish
```bash
cd /srv/fastfood
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env       # kalit, domen/IP ni to'ldiring
set -a; . ./.env; set +a
venv/bin/python manage.py migrate
venv/bin/python manage.py collectstatic --noinput
venv/bin/python manage.py createsuperuser   # super admin (/admin/) — baza yangi bo'lsa
sudo chown -R www-data:www-data /srv/fastfood/media /srv/fastfood/db.sqlite3 /srv/fastfood
```
> SECRET_KEY yaratish: `python3 -c "import secrets;print(secrets.token_urlsafe(50))"`

## 3. Ishga tushirish
```bash
sudo cp deploy/gunicorn.service /etc/systemd/system/fastfood.service
sudo systemctl daemon-reload && sudo systemctl enable --now fastfood
sudo cp deploy/nginx.conf /etc/nginx/sites-available/fastfood   # server_name ni o'zgartiring
sudo ln -s /etc/nginx/sites-available/fastfood /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```
HTTPS: `sudo certbot --nginx -d domen.uz`, so'ng `.env` da `DJANGO_HTTPS=1` va `sudo systemctl restart fastfood`.

> Baza WAL rejimida ishlaydi: `db.sqlite3` yonida `-wal`/`-shm` fayllar paydo bo'ladi. Papka `www-data` uchun yozish mumkin bo'lishi shart (yuqoridagi `chown -R` shuni bajaradi). Nusxa olishda faqat `deploy/backup.sh` dan foydalaning (faylni qo'lda ko'chirmang).

## 4. Yangilash
```bash
cd /srv/fastfood && set -a; . ./.env; set +a
venv/bin/pip install -r requirements.txt
venv/bin/python manage.py migrate
venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart fastfood
```

## 5. Zaxira nusxa
`deploy/backup.sh` bazani va rasmlarni `backups/` ga nusxalaydi (14 kun saqlaydi).
`chmod +x deploy/backup.sh` va cron: `0 3 * * * /srv/fastfood/deploy/backup.sh`

## Muhim
- `.env` faylini hech kimga bermang va gitga qo'shmang.
- Printer: USB printerni brauzer (Chrome/Edge) kassa kompyuterida ulaydi, serverga bog'liq emas.
- Baza SQLite: bitta kafe uchun yetarli. Bir nechta filial bo'lsa PostgreSQL'ga o'tish kerak.
