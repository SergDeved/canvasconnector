"""Pasos 5 y 6: subir y entregar un archivo, y verificar la entrega.

Por defecto es un ENSAYO (dry-run): comprueba todo y no hace ninguna petición POST.
Solo entrega de verdad con --entregar, después de que el alumno haya revisado el archivo.
Si la entrega queda verificada, borra su carpeta de actividades/ (salvo con --conservar).

  python entregar.py --curso 159478 --tarea 1130539 --archivo actividades/.../x.xlsx
  python entregar.py --curso 159478 --tarea 1130539 --archivo ... --entregar
  python entregar.py --curso 159478 --tarea 1130539 --verificar
"""
import argparse
import sys
from pathlib import Path

from canvas import (Canvas, CanvasError, borrar_carpeta_actividad, entregar, plan_entrega,
                    preparar_consola, verificar_entrega)


def imprimir_verificacion(v: dict) -> None:
    print(f"  Estado:     {v['estado']}")
    print(f"  Entregada:  {v['entregada_en_local']}  (intento {v['intento']})")
    for adj in v["adjuntos"]:
        print(f"  Archivo:    {adj['nombre']}  ({adj['tamano']} bytes, id {adj['id']})")


def main() -> int:
    preparar_consola()
    ap = argparse.ArgumentParser(description="Entregar un archivo en una tarea de Canvas")
    ap.add_argument("--curso", type=int, required=True)
    ap.add_argument("--tarea", type=int, required=True)
    ap.add_argument("--archivo", type=Path)
    ap.add_argument("--entregar", action="store_true",
                    help="entrega de verdad (sin esto solo es un ensayo)")
    ap.add_argument("--conservar", action="store_true",
                    help="no borra la carpeta de actividades/ tras una entrega verificada")
    ap.add_argument("--verificar", action="store_true",
                    help="solo muestra el estado actual de la entrega")
    a = ap.parse_args()

    try:
        cv = Canvas()
        if a.verificar:
            imprimir_verificacion(verificar_entrega(cv, a.curso, a.tarea))
            return 0
        if not a.archivo:
            ap.error("falta --archivo")

        plan = plan_entrega(cv, a.curso, a.tarea, a.archivo)
        print(f"Tarea:    {plan['tarea']}  (curso {a.curso}, tarea {a.tarea})")
        print(f"Vence:    {plan['vence']}")
        print(f"Archivo:  {plan['archivo']}  ({plan['tamano']} bytes)")
        print(f"Estado:   {plan['estado_actual']}"
              + (f" (ya entregada el {plan['ya_entregada_en']}; esto creará un nuevo intento)"
                 if plan["ya_entregada_en"] else ""))
        if plan["problemas"]:
            print("\nNo se puede entregar:")
            for p in plan["problemas"]:
                print(f"  - {p}")
            return 2

        if not a.entregar:
            print("\nENSAYO: todo correcto. No se ha enviado nada.")
            print("Revisa el archivo y, si está bien, repite el comando con --entregar.")
            return 0

        print("\nEntregando...")
        v = entregar(cv, a.curso, a.tarea, a.archivo)
        imprimir_verificacion(v)
        if not v["correcta"]:
            print("\nATENCIÓN: Canvas no confirma la entrega como se esperaba. Revísala en el campus.",
                  file=sys.stderr)
            return 3
        print("\nEntrega verificada.")
        if not a.conservar:
            print(borrar_carpeta_actividad(a.archivo))
    except CanvasError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
