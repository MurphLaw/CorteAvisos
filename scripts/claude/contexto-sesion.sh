#!/usr/bin/env bash
# Inyecta en el contexto de Claude Code el norte del proyecto y lo pendiente de la hoja de ruta.
# Lo ejecuta el hook SessionStart de .claude/settings.json al iniciar, reanudar, limpiar o compactar
# una sesión: lo que este script escribe en la salida estándar entra al contexto de Claude.
set -uo pipefail

raiz="${CLAUDE_PROJECT_DIR:-$(pwd)}"
roadmap="$raiz/ROADMAP.md"

echo "== AvisaCorte: contexto de inicio de sesión =="
echo "Norte: prototipo funcional en AWS que avisa por correo los cortes programados de agua y energía por barrio en Cali."
echo "La demo en vivo (cortes.femride-demo.com) debe mostrar suscripción, aviso, recordatorio, autoscaling y monitoreo. Plazo: 6 semanas. Presupuesto: USD 35."
echo "Regla: sin spec aprobada no hay código. Flujo: /especificar → /planificar → /implementar → /verificar → /hoja-de-ruta."

if [[ -f "$roadmap" ]]; then
  awk '
    /^## Semana/ { semana = $0; next }
    /^## /       { semana = ""; next }
    semana != "" && /^- \[ \]/ {
      if (foco == "") foco = semana
      if (semana == foco) { n++; pendientes[n] = $0 } else { otras++ }
    }
    END {
      if (foco == "") { print "Hoja de ruta: no hay tareas pendientes en las semanas."; exit }
      print "Foco actual (" substr(foco, 4) "): " n " tarea(s) pendiente(s):"
      for (i = 1; i <= n && i <= 12; i++) print pendientes[i]
      if (n > 12) print "… y " (n - 12) " más en esa semana."
      if (otras > 0) print "Pendientes en semanas posteriores: " otras "."
    }' "$roadmap"

  faltantes=$(awk '/^## Faltantes/ { f = 1; next } /^## / { f = 0 } f && /^- \[ \]/ { c++ } END { print c + 0 }' "$roadmap")
  echo "Faltantes sin agendar: $faltantes (ver ROADMAP.md)."
else
  echo "No se encontró ROADMAP.md en $raiz."
fi

rama=$(git -C "$raiz" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "sin repositorio git")
echo "Rama actual: $rama"
exit 0
