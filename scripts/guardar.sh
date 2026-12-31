#!/usr/bin/env bash
# Publica en main los ficheros que acaba de generar un flujo (31-12-2026).
#
#   bash scripts/guardar.sh "Mensaje del commit" docs/a.json docs/b.json
#
# Por qué existe: muchos flujos escriben en este repo a la vez. Con
# `git pull --rebase` (minutos, porque baja historial) otro flujo se adelantaba
# siempre y el push se rechazaba («fetch first»): el dato bueno se perdía.
# Aquí, en cada intento, se baja solo la punta de main (--depth=1), se ponen
# encima los ficheros propios y se empuja. Si se agotan los intentos, falla.
#
# Úsalo solo con ficheros que escribe un único flujo: gana la versión propia.
# Deja changed=true|false en GITHUB_OUTPUT.
main() {
  local msg="$1"; shift
  local rama="${GUARDAR_RAMA:-main}" max="${GUARDAR_INTENTOS:-10}" tmp f i
  salida() { if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "changed=$1" >> "$GITHUB_OUTPUT"; fi; }
  git config user.name "GitHub Actions Bot"
  git config user.email "accion@github.com"
  tmp="$(mktemp -d)"
  for f in "$@"; do
    [ -f "$f" ] || { echo "No existe $f: no se publica nada"; return 1; }
    mkdir -p "$tmp/$(dirname "$f")" && cp "$f" "$tmp/$f" || return 1
  done
  for ((i = 1; i <= max; i++)); do
    if git fetch --quiet --depth=1 origin "$rama" && git reset --quiet --hard FETCH_HEAD; then
      for f in "$@"; do mkdir -p "$(dirname "$f")"; cp "$tmp/$f" "$f" || return 1; done
      git add -- "$@" || return 1
      if git diff --cached --quiet; then
        echo "Sin cambios que guardar"; salida false; return 0
      fi
      git commit --quiet -m "$msg" || return 1
      if git push --quiet origin "HEAD:$rama"; then
        echo "Publicado (intento $i)"; salida true; return 0
      fi
    fi
    echo "Otro flujo se ha adelantado (intento $i/$max)"
    sleep $((i + RANDOM % 5))
  done
  echo "No se pudo publicar tras $max intentos"
  return 1
}
# En una sola línea: el reset puede cambiar este mismo fichero mientras corre.
main "$@"; exit $?
