"""Branche la base Neon de Keskon mange sur le Metabase Vulgatech et crée le compte partagé de la cohorte.

Usage : python3 scripts/metabase/connect_db.py http://<dns-ec2>
À lancer une fois le compte admin créé dans l'UI Metabase. Lit METABASE_DATABASE_URL
(rôle Neon en lecture seule metabase_lecture) dans .env.prod.
"""

import getpass
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

ENV_PROD = Path(__file__).resolve().parents[2] / ".env.prod"
COHORT_EMAIL = "cohorte.vulgatech@theodo.com"
DB_NAME = "Keskon mange"
DB_URL_VAR = "METABASE_DATABASE_URL"


def call(base, method, path, body=None, session=None):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body else None)
    req.add_header("Content-Type", "application/json")
    if session:
        req.add_header("X-Metabase-Session", session)
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read() or "null")


def neon_details():
    lines = ENV_PROD.read_text().splitlines() if ENV_PROD.exists() else []
    line = next((l for l in lines if l.startswith(f"{DB_URL_VAR}=")), None)
    if line is None:
        sys.exit(f"{DB_URL_VAR} absent de {ENV_PROD} : y mettre l'URL Neon du rôle metabase_lecture")
    url = urlparse(line.split("=", 1)[1].strip().strip('"'))
    return {
        "host": url.hostname,
        "port": url.port or 5432,
        "dbname": url.path.lstrip("/"),
        "user": unquote(url.username),
        "password": unquote(url.password),
        "ssl": True,
    }


def login(base):
    while True:
        email = input("Email admin Metabase [hugo.borsoni@theodo.com] : ").strip() or "hugo.borsoni@theodo.com"
        password = getpass.getpass("Mot de passe admin (sert aussi au compte cohorte) : ")
        try:
            return call(base, "POST", "/api/session", {"username": email, "password": password})["id"], password
        except urllib.error.HTTPError as err:
            if err.code not in (400, 401):
                raise
            print("Email ou mot de passe refusé par Metabase, réessaie (Ctrl-C pour quitter).\n")


def main(base):
    base = base.rstrip("/")
    details = neon_details()
    session, password = login(base)
    print("Connecté à Metabase")

    databases = call(base, "GET", "/api/database", session=session)["data"]
    if not any(db["name"] == DB_NAME for db in databases):
        db = call(base, "POST", "/api/database",
                  {"engine": "postgres", "name": DB_NAME, "details": details}, session)
        print(f"Base « {DB_NAME} » branchée (id {db['id']})")

    users = call(base, "GET", "/api/user", session=session)["data"]
    if not any(u["email"] == COHORT_EMAIL for u in users):
        try:
            call(base, "POST", "/api/user", {"first_name": "Cohorte", "last_name": "Vulgatech",
                                             "email": COHORT_EMAIL, "password": password}, session)
            print(f"Compte {COHORT_EMAIL} créé")
        except urllib.error.HTTPError as err:
            print(f"Compte cohorte non créé : {err.read().decode()}")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except urllib.error.HTTPError as err:
        sys.exit(f"Metabase a répondu {err.code} sur {err.url} : {err.read().decode()[:500]}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nAbandon")
