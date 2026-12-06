#!/bin/bash
# Despliega la despensa compartida en Fly.io desde la Mac de Felipe.
# Primera vez: crea la app, el volumen y los secretos, y sube como semilla la despensa.db local
# (más las notas privadas de notas-privadas.json, si existe). Después solo actualiza el código.
set -euo pipefail
cd "$(dirname "$0")"
FLY="${FLY:-$(command -v flyctl || command -v fly || echo "$HOME/.fly/bin/flyctl")}"
[ -x "$FLY" ] || curl -L https://fly.io/install.sh | sh
APP=$(sed -n 's/^app = "\(.*\)"/\1/p' fly.toml)
REGION=$(sed -n 's/^primary_region = "\(.*\)"/\1/p' fly.toml)
LOCAL="${DESPENSA_LOCAL:-$HOME/Magnar/despensa}"
"$FLY" auth whoami >/dev/null 2>&1 || "$FLY" auth login

BUILD=$(mktemp -d)
cp server.py auto.py Dockerfile .dockerignore fly.toml "$BUILD/"

if ! "$FLY" status -a "$APP" >/dev/null 2>&1; then
  "$FLY" apps create "$APP"
  "$FLY" volumes create despensa_datos -a "$APP" -r "$REGION" -s 1 -y
  TOKEN=$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')
  set -a; source "$HOME/.cookidoo.env"; set +a
  "$FLY" secrets set -a "$APP" --stage DESPENSA_TOKEN="$TOKEN" \
    COOKIDOO_EMAIL="$COOKIDOO_EMAIL" COOKIDOO_PASSWORD="$COOKIDOO_PASSWORD" \
    COOKIDOO_COUNTRY="${COOKIDOO_COUNTRY:-mx}" COOKIDOO_LANGUAGE="${COOKIDOO_LANGUAGE:-es-MX}"
  (umask 077; echo "$TOKEN" > "$HOME/.despensa-token")
  if [ -f "$LOCAL/despensa.db" ]; then
    sqlite3 "$LOCAL/despensa.db" ".backup $BUILD/semilla.db"
    if [ -f "$LOCAL/notas-privadas.json" ]; then
      python3 - "$BUILD/semilla.db" "$LOCAL/notas-privadas.json" <<'PY'
import json, sqlite3, sys
from datetime import datetime
con = sqlite3.connect(sys.argv[1])
con.execute("CREATE TABLE IF NOT EXISTS notas (tema TEXT PRIMARY KEY, texto TEXT NOT NULL, autor TEXT, actualizado TEXT NOT NULL)")
for tema, texto in json.load(open(sys.argv[2])).items():
    con.execute("INSERT OR REPLACE INTO notas VALUES (?,?,?,?)", (tema, texto, "carga inicial", datetime.now().isoformat(timespec="seconds")))
con.commit()
PY
    fi
  fi
fi

(cd "$BUILD" && "$FLY" deploy -a "$APP" --ha=false)
rm -rf "$BUILD"
echo "Conector: https://$APP.fly.dev/$(cat "$HOME/.despensa-token")/mcp"
