"""One-command local setup. Run:  python setup_local.py
WARNING: deletes your local test database and rebuilds it with demo data."""
import glob
import os
import subprocess
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))


def run(*args):
    print(">", *args)
    subprocess.check_call([sys.executable, *args])


run("-m", "pip", "install", "Django>=5.0,<6.0", "Pillow", "segno")
for f in glob.glob("core/migrations/0*.py") + ["db.sqlite3"]:
    if os.path.exists(f):
        os.remove(f)
run("manage.py", "makemigrations", "core")
run("manage.py", "migrate")
run("manage.py", "seed_demo")
print("\nALL DONE. Now run:  python manage.py runserver")
print("Open http://127.0.0.1:8000")
print("Staff login:  admin / admin12345   -> then open http://127.0.0.1:8000/staff/")
print("Owner login:  demo_owner / demo12345")
