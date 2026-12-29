#!/bin/bash
# Due clic per aprire Sala gara. Non installa niente.
cd "$(dirname "$0")" || exit 1
buono() { [ -x "$1" ] && "$1" -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; }
PY=""
for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
  if buono "$p"; then PY="$p"; break; fi
done
# Sul Mac /usr/bin/python3 e' vero solo se ci sono gli strumenti di Apple: se no aprirebbe una finestra di installazione.
if [ -z "$PY" ] && { [ "$(uname)" != Darwin ] || xcode-select -p >/dev/null 2>&1; } && buono /usr/bin/python3; then PY=/usr/bin/python3; fi
if [ -z "$PY" ]; then
  echo "Su questo Mac non trovo Python 3.9 o piu' nuovo."
  echo "Apri il Terminale, scrivi:  xcode-select --install"
  echo "premi Invio e segui la finestra di Apple. Poi riapri questo file."
  read -r -p "Premi Invio per chiudere. " _; exit 1
fi
exec "$PY" -I -B sala.py "$@"
