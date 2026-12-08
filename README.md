# Arif Menu
Django 5 menu directory: free pages, QR codes, dish search, Free/Silver/Gold/Diamond plans.

## Run locally (easy way)
    python setup_local.py
    python manage.py runserver
Then open http://127.0.0.1:8000. Staff panel: log in as `admin / admin12345`, open /staff/. Owner demo: `demo_owner / demo12345`.
(setup_local.py deletes the local test database and rebuilds it with demo data.)

## Plans
Edit prices/limits in `core/models.py` -> `PLAN_RULES`. To upgrade a place after payment: /admin/ -> Places -> change **Plan**.

## Deploy on Render
1. Run `makemigrations` locally and commit everything, **including `core/migrations/`**, then push to GitHub.
2. Render -> New -> Blueprint -> pick the repo (render.yaml creates the web service + PostgreSQL).
3. Fill the env vars:
   - DJANGO_SUPERUSER_USERNAME / PASSWORD / EMAIL: your admin login
   - ADMIN_URL: a secret admin address, e.g. `manage-k7x2q` (then admin is at /manage-k7x2q/)
   - CLOUDINARY_URL: photo storage (free account at cloudinary.com)
   - CHAPA_SECRET_KEY: from your Chapa merchant dashboard (use the TEST key first)
   - PAY_TELEBIRR, PAY_BANK: your account details shown for manual transfers
   - CONTACT_TELEGRAM, CONTACT_PHONE: support contacts

## Daily admin routine (this is what keeps scams out)
1. Admin -> Places -> filter "is active = No". **Call the phone number**, confirm it is real, tick Is active (and Is verified).
2. Admin -> Payments -> filter status Pending (manual transfers). Check your Telebirr/bank, then action "Confirm payment received".
3. Admin -> Reports -> handle reports; hide fake places.
