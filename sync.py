"""Sincroniza el material de un curso de Canvas con la copia local y lo convierte a texto.

  python sync.py --curso 159478                 # informe: nuevos, actualizados, retirados (no descarga nada)
  python sync.py --curso 159478 --descargar     # baja lo nuevo y lo actualizado a la copia local
  python sync.py --curso 159478 --texto         # genera _Texto/<carpeta>.md con el texto de cada tema
  python sync.py --curso 159478 --pendientes-drive          # qué falta subir a Drive
  python sync.py --curso 159478 --marcar-subido "_Texto/T7.md" --drive-id XXXX

Configuración en sync_config.json (ver sync_config.example.json). Índice por curso en
<espejo>/_sync/<curso>.json: id, tamaño, fechas y SHA-256 de cada archivo de Canvas.

Cómo detecta que un profesor ha actualizado un archivo aunque conserve el nombre:
  - mismo id con otro tamaño o modified_at, o
  - un id nuevo con el mismo nombre que uno ya conocido (Canvas reemplaza creando otro id).
  Tras descargarlo compara el SHA-256: si el contenido es idéntico solo cambiaron metadatos.
  La versión anterior se guarda en <espejo>/_sync/versiones/ antes de sobrescribir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from canvas import RAIZ, Canvas, CanvasError, html_a_texto, nombre_seguro, preparar_consola

CONFIG = RAIZ / "sync_config.json"
EXT_TEXTO = {".pdf", ".pptx", ".docx", ".doc", ".xlsx", ".html", ".txt", ".md"}
CARPETA_TEXTO = "_Texto"


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def clave_nombre(nombre: str) -> str:
    """Nombre normalizado para comparar: NFC, minúsculas, sin ' (1)' de descargas, espacios simples."""
    n = nfc(nombre).lower()
    n = re.sub(r" \(\d+\)(?=\.[^.]+$)", "", n)
    return re.sub(r"\s+", " ", n).strip()


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def cargar_config(curso: int) -> tuple[Path, dict]:
    if not CONFIG.exists():
        raise SystemExit(f"Falta {CONFIG}. Copia sync_config.example.json y ajústalo.")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    c = cfg["cursos"].get(str(curso))
    if not c:
        raise SystemExit(f"El curso {curso} no está en sync_config.json.")
    return Path(cfg["espejo"]), c


def ruta_indice(espejo: Path, curso: int) -> Path:
    return espejo / "_sync" / f"{curso}.json"


def cargar_indice(espejo: Path, curso: int) -> dict:
    p = ruta_indice(espejo, curso)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"curso": curso, "archivos": {}, "textos": {}, "drive": {}}


def guardar_indice(espejo: Path, curso: int, indice: dict) -> None:
    p = ruta_indice(espejo, curso)
    p.parent.mkdir(parents=True, exist_ok=True)
    indice["actualizado"] = datetime.now().isoformat(timespec="seconds")
    p.write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------
# Canvas
# --------------------------------------------------------------------------

def archivos_canvas(cv: Canvas, curso: int) -> list[dict]:
    """Archivos visibles del curso. Si la pestaña Archivos está oculta, los saca de los módulos."""
    try:
        return cv.get_all(f"courses/{curso}/files")
    except CanvasError as e:
        print(f"Aviso: no se pudo listar Archivos ({e}); uso los módulos.", file=sys.stderr)
    ids = {it["content_id"] for m in cv.get_all(f"courses/{curso}/modules", {"include[]": ["items"]})
           for it in m.get("items") or [] if it.get("type") == "File"}
    salida = []
    for i in sorted(ids):
        try:
            salida.append(cv.get(f"files/{i}"))
        except CanvasError:
            pass
    return salida


def modulo_por_archivo(cv: Canvas, curso: int) -> dict[int, str]:
    mapa = {}
    for m in cv.get_all(f"courses/{curso}/modules", {"include[]": ["items"]}):
        for it in m.get("items") or []:
            if it.get("type") == "File":
                mapa[it["content_id"]] = m.get("name", "")
    return mapa


def carpeta_propuesta(nombre: str, modulo: str) -> str:
    """Destino sugerido para un archivo nuevo según el módulo y el nombre."""
    m = re.search(r"(?:tema|unidad|t)\s*\.?\s*(\d+)", modulo or "", re.I) or re.search(r"tema\s*(\d+)", nombre, re.I)
    if re.search(r"gu[ií]a docente|guia de aprendizaje|programa", f"{modulo} {nombre}", re.I):
        return "00 Guía docente"
    if not m:
        return "_Sin clasificar"
    tema = f"T{int(m.group(1))}"
    if re.search(r"ejercicio|caso|plantilla|actividad|ejemplo|pr[aá]ctic|soluci", nombre, re.I):
        return f"{tema}/Ejercicios"
    if re.search(r"\.(pptx?|pdf)$", nombre, re.I) and re.search(r"tema|presentaci", nombre, re.I):
        return f"{tema}/Temario"
    return f"{tema}/Anexos"


# --------------------------------------------------------------------------
# Comparación
# --------------------------------------------------------------------------

def inicializar_indice(base: Path, ficheros: list[dict], indice: dict) -> None:
    """Primera vez: empareja cada archivo de Canvas con las copias locales por nombre y tamaño."""
    locales: dict[tuple[str, int], list[Path]] = {}
    for p in base.rglob("*"):
        if p.is_file() and "Mi entrega" not in p.parts and CARPETA_TEXTO not in p.parts:
            locales.setdefault((clave_nombre(p.name), p.stat().st_size), []).append(p)
    for f in ficheros:
        rutas = locales.get((clave_nombre(f["display_name"]), f.get("size")), [])
        if rutas:
            indice["archivos"][str(f["id"])] = registro(f, base, rutas, sha256(rutas[0]))


def registro(f: dict, base: Path, rutas: list[Path], huella: str | None) -> dict:
    return {
        "nombre": f["display_name"],
        "tamano": f.get("size"),
        "modified_at": f.get("modified_at"),
        "updated_at": f.get("updated_at"),
        "sha256": huella,
        "rutas": sorted({str(r.relative_to(base)).replace("\\", "/") for r in rutas}),
    }


def comparar(ficheros: list[dict], indice: dict) -> dict:
    conocidos = indice["archivos"]
    por_nombre = {clave_nombre(v["nombre"]): k for k, v in conocidos.items()}
    ids_canvas = {str(f["id"]) for f in ficheros}
    res = {"nuevos": [], "actualizados": [], "sin_cambios": [], "retirados": []}
    for f in ficheros:
        fid = str(f["id"])
        if fid in conocidos:
            r = conocidos[fid]
            if r["tamano"] != f.get("size") or r["modified_at"] != f.get("modified_at"):
                res["actualizados"].append((f, fid, "mismo id, distinto tamaño o fecha"))
            else:
                res["sin_cambios"].append(f)
        elif (viejo := por_nombre.get(clave_nombre(f["display_name"]))) and viejo not in ids_canvas:
            res["actualizados"].append((f, viejo, "reemplazado (id nuevo con el mismo nombre)"))
        else:
            res["nuevos"].append(f)
    reemplazados = {v for _, v, _ in res["actualizados"]}
    res["retirados"] = [v for k, v in conocidos.items() if k not in ids_canvas and k not in reemplazados]
    return res


# --------------------------------------------------------------------------
# Conversión a texto
# --------------------------------------------------------------------------

def texto_de(ruta: Path) -> str:
    ext = ruta.suffix.lower()
    try:
        if ext == ".pdf":
            import pdfplumber
            paginas = []
            with pdfplumber.open(ruta) as pdf:
                for i, pag in enumerate(pdf.pages, 1):
                    t = (pag.extract_text() or "").strip()
                    if t:
                        paginas.append(f"[Página {i}]\n{t}")
                n = len(pdf.pages)
            if not paginas:
                return f"(PDF escaneado de {n} páginas, sin capa de texto: hay que abrirlo como imagen)"
            return "\n\n".join(paginas)
        if ext == ".pptx":
            from pptx import Presentation
            salida = []
            for i, diapo in enumerate(Presentation(ruta).slides, 1):
                textos = []
                for forma in diapo.shapes:
                    if forma.has_text_frame:
                        t = forma.text_frame.text.strip()
                        if t:
                            textos.append(t)
                    if getattr(forma, "has_table", False) and forma.has_table:
                        for fila in forma.table.rows:
                            textos.append(" | ".join(c.text.strip() for c in fila.cells))
                if diapo.has_notes_slide:
                    notas = diapo.notes_slide.notes_text_frame.text.strip()
                    if notas:
                        textos.append(f"Notas: {notas}")
                salida.append(f"[Diapositiva {i}]\n" + "\n".join(textos))
            return "\n\n".join(salida)
        if ext == ".docx":
            import docx
            d = docx.Document(ruta)
            partes = [p.text for p in d.paragraphs if p.text.strip()]
            for tabla in d.tables:
                for fila in tabla.rows:
                    partes.append(" | ".join(c.text.strip() for c in fila.cells))
            return "\n".join(partes)
        if ext == ".doc":
            return texto_doc_word(ruta)
        if ext == ".xlsx":
            try:
                return texto_xlsx(ruta)
            except Exception:
                return texto_excel_com(ruta)  # .xls antiguo con extensión .xlsx, u otro formato raro
        if ext == ".html":
            return html_a_texto(ruta.read_text(encoding="utf-8", errors="replace"))
        if ext in (".txt", ".md"):
            return ruta.read_text(encoding="utf-8", errors="replace")
    except Exception as e:  # un archivo dañado no debe parar la sincronización
        if re.search(r"contrase|password|encrypt", str(e), re.I):
            return "(Archivo protegido con contraseña: no se puede leer sin ella)"
        return f"(No se pudo extraer el texto: {e})"
    return ""


def texto_doc_word(ruta: Path) -> str:
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    try:
        doc = word.Documents.Open(str(ruta), ReadOnly=True, AddToRecentFiles=False)
        texto = doc.Content.Text
        doc.Close(False)
    finally:
        word.Quit()
    return texto.replace("\r", "\n").strip()


def texto_excel_com(ruta: Path, max_celdas: int = 400) -> str:
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    app.Visible = False
    app.DisplayAlerts = False
    salida = []
    try:
        wb = app.Workbooks.Open(str(ruta), ReadOnly=True, UpdateLinks=0)
        for ws in wb.Worksheets:
            lineas, n = [], 0
            for c in ws.UsedRange.Cells:
                if n >= max_celdas:
                    break
                f = c.Formula
                if f not in (None, ""):
                    n += 1
                    lineas.append(f"{c.Address.replace('$', '')}: {f}")
            salida.append(f"[Hoja {ws.Name}]\n" + "\n".join(lineas))
        wb.Close(False)
    finally:
        app.Quit()
    return "\n\n".join(salida)


def texto_xlsx(ruta: Path, max_celdas: int = 400) -> str:
    import openpyxl
    if ruta.stat().st_size > 15 * 1024 * 1024:
        return f"(Excel de {ruta.stat().st_size // (1024 * 1024)} MB: demasiado grande para resumirlo)"
    wb_f = openpyxl.load_workbook(ruta, read_only=True, data_only=False)
    salida = []
    for ws in wb_f.worksheets:
        lineas, n = [], 0
        for fila in ws.iter_rows():
            for c in fila:
                if c.value is None or n >= max_celdas:
                    continue
                n += 1
                lineas.append(f"{c.coordinate}: {c.value}")
        extra = " (recortado)" if n >= max_celdas else ""
        salida.append(f"[Hoja {ws.title}]{extra}\n" + "\n".join(lineas))
    wb_f.close()
    return "\n\n".join(salida)


def generar_textos(base: Path, indice: dict) -> list[Path]:
    """Un .md por carpeta de primer nivel (T1, T2, 00 Guía docente…). Solo regenera lo que ha cambiado."""
    grupos: dict[str, list[Path]] = {}
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base)
        if (p.is_file() and p.suffix.lower() in EXT_TEXTO and len(rel.parts) > 1
                and rel.parts[0] != CARPETA_TEXTO and "Mi entrega" not in rel.parts):
            grupos.setdefault(rel.parts[0], []).append(p)
    destino = base / CARPETA_TEXTO
    destino.mkdir(exist_ok=True)
    generados = []
    for grupo, rutas in grupos.items():
        firma = hashlib.sha256("".join(f"{r}{r.stat().st_size}{r.stat().st_mtime_ns}" for r in rutas)
                               .encode()).hexdigest()
        salida = destino / f"{nombre_seguro(grupo)}.md"
        if indice["textos"].get(grupo) == firma and salida.exists():
            continue
        partes = [f"# {base.name} · {grupo}", "",
                  f"_Texto extraído automáticamente el {datetime.now():%d/%m/%Y} de {len(rutas)} archivo(s)._", ""]
        vistos: dict[str, str] = {}
        for r in rutas:
            rel = r.relative_to(base).as_posix()
            huella = sha256(r)
            if huella in vistos:
                partes += [f"## {rel}", "", f"(Idéntico a {vistos[huella]})", ""]
                continue
            vistos[huella] = rel
            partes += [f"## {rel}", "", texto_de(r) or "(sin texto)", ""]
        salida.write_text("\n".join(partes), encoding="utf-8")
        indice["textos"][grupo] = firma
        indice["drive"].pop(f"{CARPETA_TEXTO}/{salida.name}", None)  # cambió: hay que volver a subirlo
        generados.append(salida)
    return generados


# --------------------------------------------------------------------------
# Programa
# --------------------------------------------------------------------------

def main() -> int:
    preparar_consola()
    ap = argparse.ArgumentParser(description="Sincronizar material de Canvas con la copia local")
    ap.add_argument("--curso", type=int, required=True)
    ap.add_argument("--descargar", action="store_true", help="baja lo nuevo y lo actualizado")
    ap.add_argument("--texto", action="store_true", help="genera los .md de texto por tema")
    ap.add_argument("--pendientes-drive", action="store_true", help="lista lo que falta subir a Drive")
    ap.add_argument("--marcar-subido", metavar="RUTA", help="ruta relativa ya subida a Drive")
    ap.add_argument("--drive-id", help="id de Drive del archivo subido (con --marcar-subido)")
    a = ap.parse_args()

    espejo, cfg = cargar_config(a.curso)
    base = espejo / cfg["carpeta"]
    indice = cargar_indice(espejo, a.curso)

    if a.marcar_subido:
        indice["drive"][a.marcar_subido.replace("\\", "/")] = a.drive_id or "subido"
        guardar_indice(espejo, a.curso, indice)
        print(f"Marcado como subido: {a.marcar_subido}")
        return 0

    try:
        cv = Canvas()
        ficheros = archivos_canvas(cv, a.curso)
        if not indice["archivos"]:
            print("Primera sincronización: emparejando con la copia local por nombre y tamaño...")
            inicializar_indice(base, ficheros, indice)
        res = comparar(ficheros, indice)
        modulos = modulo_por_archivo(cv, a.curso) if (res["nuevos"]) else {}

        print(f"\n{cfg['carpeta']} (curso {a.curso}): {len(ficheros)} archivos en Canvas")
        print(f"  Sin cambios:   {len(res['sin_cambios'])}")
        print(f"  Nuevos:        {len(res['nuevos'])}")
        for f in res["nuevos"]:
            dest = carpeta_propuesta(f["display_name"], modulos.get(f["id"], ""))
            print(f"    + {f['display_name']}  ({f.get('size', 0) // 1024} KB, subido {f.get('created_at', '')[:10]}) -> {dest}/")
        print(f"  Actualizados:  {len(res['actualizados'])}")
        for f, viejo, motivo in res["actualizados"]:
            print(f"    * {f['display_name']}  ({motivo}; modificado {f.get('modified_at', '')[:10]})")
        print(f"  Retirados de Canvas: {len(res['retirados'])}")
        for r in res["retirados"]:
            print(f"    - {r['nombre']}  (se conserva la copia local)")

        if a.descargar:
            for f in res["nuevos"]:
                dest = base / carpeta_propuesta(f["display_name"], modulos.get(f["id"], ""))
                ruta = cv.descargar_archivo(f["id"], dest)
                indice["archivos"][str(f["id"])] = registro(f, base, [ruta], sha256(ruta))
                indice["archivos"][str(f["id"])]["pendiente_drive"] = True
                print(f"  Descargado: {ruta.relative_to(base)}")
            for f, viejo, motivo in res["actualizados"]:
                previo = indice["archivos"].pop(viejo)
                tmp = cv.descargar_archivo(f["id"], espejo / "_sync" / "tmp")
                huella = sha256(tmp)
                rutas = [base / r for r in previo["rutas"]] or [base / "_Sin clasificar" / tmp.name]
                if huella == previo.get("sha256"):
                    print(f"  {f['display_name']}: mismo contenido, solo cambiaron metadatos.")
                else:
                    sello = datetime.now().strftime("%Y%m%d")
                    for r in rutas:
                        if r.exists():
                            copia = espejo / "_sync" / "versiones" / f"{r.stem} ({sello}){r.suffix}"
                            copia.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(r, copia)
                        r.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(tmp, r)
                        indice["drive"].pop(str(r.relative_to(base)).replace("\\", "/"), None)
                    print(f"  ACTUALIZADO: {f['display_name']} (versión anterior en _sync/versiones/)")
                tmp.unlink()
                indice["archivos"][str(f["id"])] = registro(f, base, rutas, huella)
                if huella != previo.get("sha256"):
                    indice["archivos"][str(f["id"])]["pendiente_drive"] = True
    except CanvasError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if a.texto:
        generados = generar_textos(base, indice)
        print(f"\nTextos: {len(generados)} regenerado(s) en {base / CARPETA_TEXTO}")
        for g in generados:
            print(f"  {g.name}  ({g.stat().st_size // 1024} KB)")

    guardar_indice(espejo, a.curso, indice)

    if a.pendientes_drive or a.texto:
        pend = [p.relative_to(base).as_posix() for p in sorted((base / CARPETA_TEXTO).glob("*.md"))
                if p.relative_to(base).as_posix() not in indice["drive"]] if (base / CARPETA_TEXTO).exists() else []
        pend += [r for v in indice["archivos"].values() for r in v["rutas"]
                 if r not in indice["drive"] and v.get("pendiente_drive")]
        print(f"\nPendiente de subir a Drive: {len(pend)}")
        for p in pend:
            print(f"  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
