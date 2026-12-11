"""Paso 3 (apoyo): recalcular un .xlsx con Excel y mostrar los resultados para revisarlos.

openpyxl escribe fórmulas pero no las calcula. Este script abre el libro con Excel
(sin ventana), recalcula todo, guarda y lee los valores resultantes.
Si no hay Excel, intenta LibreOffice (soffice) en modo headless.

  python recalcular.py actividades/x/actividad_practica_4_sergioBlanco.xlsx
  python recalcular.py archivo.xlsx --celdas "Hoja1!B5" "Hoja1!C10:C14"
  python recalcular.py archivo.xlsx --abrir      # lo abre en Excel para revisarlo
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import openpyxl

from canvas import preparar_consola


def recalcular_excel(ruta: Path) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    app.Visible = False
    app.DisplayAlerts = False
    try:
        wb = app.Workbooks.Open(str(ruta))
        app.CalculateFull()
        wb.Save()
        wb.Close(False)
    finally:
        app.Quit()


def recalcular_libreoffice(ruta: Path) -> None:
    soffice = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
    if not Path(soffice).exists():
        raise RuntimeError("No hay Excel ni LibreOffice para recalcular.")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([soffice, "--headless", "--calc", "--convert-to", "xlsx",
                        "--outdir", tmp, str(ruta)], check=True, capture_output=True, timeout=180)
        shutil.copyfile(Path(tmp) / ruta.name, ruta)


def recalcular(ruta: Path) -> str:
    try:
        recalcular_excel(ruta)
        return "Excel"
    except ImportError:
        pass
    except Exception as e:  # Excel no instalado o fallo de COM
        print(f"Aviso: Excel no pudo recalcular ({e}); probando LibreOffice.", file=sys.stderr)
    recalcular_libreoffice(ruta)
    return "LibreOffice"


def mostrar_valores(ruta: Path, celdas: list[str] | None) -> int:
    """Imprime valores calculados. Devuelve el número de celdas con error (#DIV/0!, #REF!...)."""
    wb_val = openpyxl.load_workbook(ruta, data_only=True)
    wb_form = openpyxl.load_workbook(ruta, data_only=False)
    errores = 0

    def linea(hoja, celda_val, celda_form):
        nonlocal errores
        v = celda_val.value
        f = celda_form.value
        if isinstance(v, str) and v.startswith("#"):
            errores += 1
        formula = f"   <- {f}" if isinstance(f, str) and f.startswith("=") else ""
        print(f"  {hoja}!{celda_val.coordinate:<7} = {v!r}{formula}")

    if celdas:
        for ref in celdas:
            hoja, rango = ref.split("!", 1) if "!" in ref else (wb_val.sheetnames[0], ref)
            hoja = hoja.strip("'")
            val = wb_val[hoja][rango]
            frm = wb_form[hoja][rango]
            if not isinstance(val, tuple):
                val, frm = ((val,),), ((frm,),)
            elif val and not isinstance(val[0], tuple):
                val, frm = (val,), (frm,)
            for fila_v, fila_f in zip(val, frm):
                for cv, cf in zip(fila_v, fila_f):
                    linea(hoja, cv, cf)
    else:
        # Sin celdas indicadas: muestra todas las celdas con fórmula.
        for hoja in wb_form.sheetnames:
            for fila in wb_form[hoja].iter_rows():
                for cf in fila:
                    if isinstance(cf.value, str) and cf.value.startswith("="):
                        linea(hoja, wb_val[hoja][cf.coordinate], cf)
    sin_calcular = any(
        isinstance(cf.value, str) and cf.value.startswith("=") and wb_val[h][cf.coordinate].value is None
        for h in wb_form.sheetnames for fila in wb_form[h].iter_rows() for cf in fila
    )
    if sin_calcular:
        print("Aviso: hay fórmulas sin valor calculado guardado.", file=sys.stderr)
    return errores


def main() -> int:
    preparar_consola()
    ap = argparse.ArgumentParser(description="Recalcular un Excel y mostrar resultados")
    ap.add_argument("archivo", type=Path)
    ap.add_argument("--celdas", nargs="*", help='celdas o rangos, p. ej. "Hoja1!B5" "Hoja1!C2:C9"')
    ap.add_argument("--sin-recalcular", action="store_true", help="solo lee los valores guardados")
    ap.add_argument("--abrir", action="store_true", help="abre el archivo al terminar")
    a = ap.parse_args()
    ruta = a.archivo.resolve()
    if not ruta.is_file():
        print(f"Error: no existe {ruta}", file=sys.stderr)
        return 1
    if not a.sin_recalcular:
        motor = recalcular(ruta)
        print(f"Recalculado con {motor}: {ruta}")
    errores = mostrar_valores(ruta, a.celdas)
    if errores:
        print(f"\nATENCIÓN: {errores} celda(s) con error de fórmula.", file=sys.stderr)
    if a.abrir:
        os.startfile(ruta)  # type: ignore[attr-defined]
    return 4 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
