#!/usr/bin/env bash
# Tercer nodo del IPCEER en un servidor gratuito de Oracle Cloud (Ubuntu). D-83.
#
# Instalar (una sola vez, en la consola SSH del servidor):
#   curl -fsSL https://raw.githubusercontent.com/tadeobessega/ipceer/main/scripts/nodo_oracle.sh | bash -s instalar
# Después corre solo con cron: "diario" a las 05:30, 11:30 y 19:30 (hora de Argentina) y "guardia" cada 2 h.
#
# Qué hace en "diario": trae el código nuevo, prueba si el portal de SEPA le responde (a GitHub le da
# 403), baja y procesa SEPA, sube a GitHub los zips y paneles que falten y deja su latido
# estado_oracle.json (con el final del registro) en el release, para revisarlo desde cualquier lado.
set -uo pipefail
MODO="${1:-diario}"
R="tadeobessega/ipceer"
BASE="$HOME/ipceer"
export IPCEER_NODO=oracle
export IPCEER_ARCHIVO="$HOME/SEPA"
export TZ="America/Argentina/Buenos_Aires"
export POLARS_MAX_THREADS=2
export PYTHONIOENCODING=utf-8

instalar() {
  set -e
  sudo timedatectl set-timezone America/Argentina/Buenos_Aires || true
  sudo apt-get update -y
  sudo apt-get install -y git python3 python3-venv python3-pip curl jq tesseract-ocr tesseract-ocr-spa poppler-utils
  if ! command -v gh >/dev/null; then
    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /etc/apt/sources.list.d/github-cli.list >/dev/null
    sudo apt-get update -y && sudo apt-get install -y gh
  fi
  # 8 GB de memoria de intercambio por las dudas
  if [ ! -f /swapfile ]; then sudo fallocate -l 8G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab; fi
  [ -d "$BASE/.git" ] || git clone "https://github.com/$R.git" "$BASE"
  cd "$BASE"
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -e ".[ponderadores]"
  mkdir -p "$IPCEER_ARCHIVO" logs
  if ! gh auth status >/dev/null 2>&1; then
    echo
    echo "Pegá el token de GitHub (empieza con github_pat_) y apretá Enter:"
    read -r TOKEN </dev/tty
    echo "$TOKEN" | gh auth login --with-token
  fi
  gh auth setup-git
  # tareas programadas (cron)
  ( crontab -l 2>/dev/null | grep -v nodo_oracle.sh
    echo "30 5,11,19 * * * bash $BASE/scripts/nodo_oracle.sh diario >> $BASE/logs/cron.log 2>&1"
    echo "15 */2 * * * bash $BASE/scripts/nodo_oracle.sh guardia >> $BASE/logs/cron.log 2>&1" ) | crontab -
  echo "Instalado. Primera corrida de prueba:"
  bash "$BASE/scripts/nodo_oracle.sh" diario
}

LOG="$BASE/logs/oracle_$(date +%F_%H%M).log"
log() { echo "$(date +%FT%T) $*" | tee -a "$LOG"; }

latido() {  # $1 = resultado
  local ult sepa_ok
  ult=$(ls "$IPCEER_ARCHIVO"/sepa_*.zip 2>/dev/null | sort | tail -1 | sed -E 's/.*sepa_([0-9-]+)\.zip/\1/')
  sepa_ok=$(cat "$BASE/logs/sepa_responde" 2>/dev/null || echo "?")
  jq -n --arg c "$(date +%FT%T)" --arg u "${ult:-}" --arg r "$1" --arg s "$sepa_ok" \
        --arg v "$(git -C "$BASE" rev-parse --short HEAD)" --arg t "$(tail -40 "$LOG" 2>/dev/null)" \
     '{corrida:$c, ultimo_dia:$u, nodo:"oracle", resultado:$r, sepa_responde:$s, version:$v, final_del_log:$t}' \
     > /tmp/estado_oracle.json
  gh release upload sepa-archivo /tmp/estado_oracle.json --clobber -R "$R" >/dev/null 2>&1 || true
}

subir() {  # zips de los últimos 14 días y paneles que falten en GitHub
  local arriba desde err=0
  arriba=$(gh release view sepa-archivo -R "$R" --json assets -q '.assets[].name' 2>/dev/null) || { log "no se pudo leer el release"; return 1; }
  desde="sepa_$(date -d '-14 days' +%F)"
  for z in "$IPCEER_ARCHIVO"/sepa_*.zip; do
    [ -e "$z" ] || continue
    n=$(basename "$z")
    [[ "$n" < "$desde" ]] && continue
    grep -qx "$n" <<<"$arriba" && continue
    log "Subiendo $n"
    gh release upload sepa-archivo "$z" -R "$R" >>"$LOG" 2>&1 || { log "ERROR al subir $n"; err=1; }
  done
  "$BASE/.venv/bin/python" "$BASE/scripts/subir_paneles.py" >>"$LOG" 2>&1 || err=1
  return $err
}

diario() {
  cd "$BASE" || exit 1
  # no correr dos veces a la vez; una corrida de más de 6 horas se da por colgada
  exec 9>/tmp/ipceer_oracle.lock
  if ! flock -n 9; then log "Hay otra corrida en curso."; exit 0; fi
  log "Inicio ($MODO)"
  git pull --ff-only -q origin main >>"$LOG" 2>&1 || log "git pull falló"
  .venv/bin/pip install -q -e ".[ponderadores]" --timeout 20 --retries 1 >>"$LOG" 2>&1 || true
  # ¿el portal de SEPA le responde a este servidor?
  code=$(curl -s -o /dev/null -m 30 -w "%{http_code}" "https://datos.produccion.gob.ar/api/3/action/package_show?id=sepa-precios")
  echo "$code" > logs/sepa_responde
  log "Portal de SEPA: HTTP $code"
  res="ok"
  if [ "$code" = "200" ]; then
    timeout 3h .venv/bin/python -m ipceer.cli descargar >>"$LOG" 2>&1 || { log "descarga con errores"; res="con errores"; }
    timeout 3h .venv/bin/python -m ipceer.cli procesar >>"$LOG" 2>&1 || { log "procesamiento con errores"; res="con errores"; }
    subir || res="con errores"
  else
    res="SEPA no responde ($code)"
  fi
  log "Fin: $res"
  latido "$res"
}

case "$MODO" in
  instalar) instalar ;;
  diario|guardia) diario ;;
  *) echo "uso: nodo_oracle.sh instalar|diario|guardia"; exit 1 ;;
esac
