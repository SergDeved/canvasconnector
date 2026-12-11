"""Paso 1: localizar actividades.

  python buscar.py                          # cursos activos + tareas pendientes de todos
  python buscar.py --curso 159478           # tareas sin entregar del curso
  python buscar.py --curso 159478 --todas   # todas las tareas del curso
  python buscar.py --curso 159478 --texto "practica 4"
  python buscar.py --curso 159478 --tarea 1130539   # enunciado, adjuntos y estado
"""
import argparse
import sys
from datetime import date

from canvas import Canvas, CanvasError, fecha_local, preparar_consola, ver_tarea


def listar_cursos_y_pendientes(cv: Canvas) -> None:
    cursos = cv.get_all("courses", {"enrollment_state": "active"})
    print("Cursos activos:")
    for c in cursos:
        if c.get("name"):
            print(f"  {c['id']:>8}  {c['name']}")
    items = cv.get_all("planner/items", {"start_date": date.today().isoformat()}, limite=200)
    print("\nPendiente desde hoy (todas las asignaturas):")
    hay = False
    for it in items:
        if it.get("plannable_type") not in ("assignment", "quiz", "discussion_topic"):
            continue
        subs = it.get("submissions") or {}
        if isinstance(subs, dict) and subs.get("submitted"):
            continue
        p = it.get("plannable") or {}
        hay = True
        print(f"  {fecha_local(it.get('plannable_date')):>16}  curso {it.get('course_id')}  "
              f"tarea {it.get('plannable_id')}  {p.get('title') or p.get('name')}")
    if not hay:
        print("  (nada pendiente)")


def listar_tareas(cv: Canvas, curso: int, todas: bool, texto: str | None) -> None:
    params = {"include[]": ["submission"], "order_by": "due_at"}
    if texto:
        params["search_term"] = texto
    tareas = cv.get_all(f"courses/{curso}/assignments", params)
    n = 0
    for a in tareas:
        sub = a.get("submission") or {}
        estado = sub.get("workflow_state", "unsubmitted")
        if not todas and not texto and estado != "unsubmitted":
            continue
        n += 1
        print(f"  {a['id']:>8}  {fecha_local(a.get('due_at')):>16}  [{estado}]  {a['name']}"
              f"  ({', '.join(a.get('submission_types', []))})")
    if n == 0:
        print("  (no hay tareas que mostrar; prueba --todas)")


def mostrar_tarea(cv: Canvas, curso: int, tarea: int) -> None:
    t = ver_tarea(cv, curso, tarea)
    print(f"{t['nombre']}  (curso {curso}, tarea {t['id']})")
    print(f"  Vence: {t['vence_local']}   Estado: {t['estado_entrega']}   "
          f"Bloqueada: {'sí' if t['bloqueada'] else 'no'}")
    print(f"  Entrega: {', '.join(t['tipos_entrega'])}   "
          f"Extensiones: {', '.join(t['extensiones_permitidas']) or 'cualquiera'}")
    if t["archivos_enunciado"]:
        print(f"  Adjuntos del enunciado (file ids): {', '.join(map(str, t['archivos_enunciado']))}")
    print("\n" + (t["enunciado"] or "(sin enunciado)"))
    if t["rubrica"]:
        print("\nRúbrica:")
        for c in t["rubrica"]:
            print(f"  - {c['criterio']} ({c['puntos']} pts)")


def main() -> int:
    preparar_consola()
    ap = argparse.ArgumentParser(description="Buscar tareas en Canvas")
    ap.add_argument("--curso", type=int)
    ap.add_argument("--tarea", type=int)
    ap.add_argument("--texto", help="filtra por nombre de la tarea")
    ap.add_argument("--todas", action="store_true", help="incluye las ya entregadas")
    a = ap.parse_args()
    try:
        cv = Canvas()
        if a.tarea and a.curso:
            mostrar_tarea(cv, a.curso, a.tarea)
        elif a.curso:
            listar_tareas(cv, a.curso, a.todas, a.texto)
        else:
            listar_cursos_y_pendientes(cv)
    except CanvasError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
