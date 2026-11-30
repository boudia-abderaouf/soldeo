"""Test de fumee : demarre l'app sur une base vide, cree un compte et ouvre chaque page.

Echoue si une page renvoie une erreur 500 ou si l'inscription ne connecte pas l'utilisateur.

    python tests/smoke_test.py

Utilise toujours une base SQLite temporaire : la vraie base locale n'est jamais touchee.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

tmp_dir = tempfile.mkdtemp(prefix="soldeo-ci-")
os.environ["BUDGET_DATABASE_URL"] = "sqlite:///" + Path(tmp_dir, "ci.sqlite3").as_posix()

from flask import url_for  # noqa: E402

from webapp.app import app  # noqa: E402

app.config["PROPAGATE_EXCEPTIONS"] = False  # un crash renvoie 500 au lieu de lever
client = app.test_client()

with app.test_request_context():
    register_url = url_for("register")
    dashboard_url = url_for("dashboard")

failures = []

response = client.get("/")
if response.status_code >= 500:
    failures.append(f"GET / -> {response.status_code}")

password = "Ci-Test-Pass-2026!"
response = client.post(
    register_url,
    data={"email": "ci@example.com", "password": password, "password_confirmation": password},
)
if response.status_code >= 500:
    failures.append(f"POST {register_url} -> {response.status_code}")

response = client.get(dashboard_url)
if response.status_code != 200:
    failures.append(f"GET {dashboard_url} -> {response.status_code} (inscription ou connexion en echec ?)")

checked = 0
for rule in app.url_map.iter_rules():
    if rule.endpoint in {"static", "logout"} or rule.arguments or "GET" not in rule.methods:
        continue
    response = client.get(rule.rule)
    checked += 1
    if response.status_code >= 500:
        failures.append(f"GET {rule.rule} -> {response.status_code}")

print(f"{checked} pages verifiees")
if failures:
    print("ECHEC :")
    for failure in failures:
        print(f"  {failure}")
    sys.exit(1)
print("OK")
