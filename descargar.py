"""Paso 2: descargar el enunciado y los adjuntos de una tarea.

  python descargar.py --curso 159478 --tarea 1130539
  -> actividades/<nombre-de-la-tarea>/enunciado.md + plantillas y adjuntos
"""
import argparse
import sys
from pathlib import Path

from canvas import RAIZ, Canvas, CanvasError, preparar_consola, slug, ver_tarea


def descargar(cv: Canvas, curso: int, tarea: int, destino: Path | None = None) -> Path:
    t = ver_tarea(cv, curso, tarea)
    carpeta = destino or (RAIZ / "actividades" / slug(t["nombre"]))
    carpeta.mkdir(parents=True, exist_ok=True)

    lineas = [
        f"# {t['nombre']}",
        "",
        f"- Curso: {curso} | Tarea: {t['id']}",
        f"- Vence: {t['vence_local']}",
        f"- Entrega: {', '.join(t['tipos_entrega'])}",
        f"- Extensiones permitidas: {', '.join(t['extensiones_permitidas']) or 'cualquiera'}",
        f"- Estado de mi entrega: {t['estado_entrega']}",
        f"- URL: {t['url']}",
        "",
        "## Enunciado",
        "",
        t["enunciado"] or "(sin enunciado)",
    ]
    if t["rubrica"]:
        lineas += ["", "## Rúbrica", ""]
        lineas += [f"- {c['criterio']} ({c['puntos']} pts): {c['detalle'] or ''}".rstrip(": ")
                   for c in t["rubrica"]]
    (carpeta / "enunciado.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Enunciado: {carpeta / 'enunciado.md'}")

    for fid in t["archivos_enunciado"]:
        try:
            ruta = cv.descargar_archivo(fid, carpeta)
            print(f"Adjunto:   {ruta}")
        except CanvasError as e:
            print(f"Aviso: no se pudo bajar el archivo {fid}: {e}", file=sys.stderr)
    if not t["archivos_enunciado"]:
        print("La tarea no enlaza archivos en el enunciado.")
    return carpeta


def main() -> int:
    preparar_consola()
    ap = argparse.ArgumentParser(description="Descargar enunciado y adjuntos de una tarea")
    ap.add_argument("--curso", type=int, required=True)
    ap.add_argument("--tarea", type=int, required=True)
    ap.add_argument("--dir", type=Path, help="carpeta de destino (por defecto actividades/<tarea>)")
    a = ap.parse_args()
    try:
        descargar(Canvas(), a.curso, a.tarea, a.dir)
    except CanvasError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
