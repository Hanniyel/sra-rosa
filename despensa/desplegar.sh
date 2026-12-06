#!/bin/bash
# Despliega la despensa compartida en Fly.io desde la Mac de Felipe.
# Primera vez: crea la app, el volumen, los secretos y sube despensa.db actual.
# Después: solo vuelve a desplegar el código.
set -euo pipefail
cd "$(dirname "$0")"
FLY="${FLY:-$HOME/.fly/bin/flyctl}"
[ -x "$FLY" ] || curl -L https://fly.io/install.sh | sh
APP=$(sed -n 's/^app = "\(.*\)"/\1/p' fly.toml)
REGION=$(sed -n 's/^primary_region = "\(.*\)"/\1/p' fly.toml)
"$FLY" auth whoami >/dev/null 2>&1 || "$FLY" auth login

if ! "$FLY" status -a "$APP" >/dev/null 2>&1; then
  "$FLY" apps create "$APP"
  "$FLY" volumes create despensa_datos -a "$APP" -r "$REGION" -s 1 -y
  TOKEN=$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')
  set -a; source "$HOME/.cookidoo.env"; set +a
  "$FLY" secrets set -a "$APP" --stage DESPENSA_TOKEN="$TOKEN" \
    COOKIDOO_EMAIL="$COOKIDOO_EMAIL" COOKIDOO_PASSWORD="$COOKIDOO_PASSWORD" \
    COOKIDOO_COUNTRY="${COOKIDOO_COUNTRY:-mx}" COOKIDOO_LANGUAGE="${COOKIDOO_LANGUAGE:-es-MX}"
  umask 077; echo "$TOKEN" > "$HOME/.despensa-token"
  PRIMERA=1
fi

"$FLY" deploy -a "$APP" --ha=false

if [ "${PRIMERA:-0}" = 1 ] && [ -f "$HOME/Magnar/despensa/despensa.db" ]; then
  sqlite3 "$HOME/Magnar/despensa/despensa.db" ".backup /tmp/despensa-subir.db"
  "$FLY" ssh sftp shell -a "$APP" <<<"put /tmp/despensa-subir.db /data/despensa.db"
  "$FLY" machine restart -a "$APP" $("$FLY" machine list -a "$APP" -q | head -1)
fi
echo "Conector: https://$APP.fly.dev/$(cat "$HOME/.despensa-token")/mcp"
