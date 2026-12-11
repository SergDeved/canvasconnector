"""Sincroniza el material de un curso de Canvas con una copia local, lo convierte a texto
y prepara la subida a Google Drive.

Uso habitual:
  python sync.py --curso 159478                  # informe: qué hay nuevo, actualizado o retirado (no baja nada)
  python sync.py --curso 159478 --descargar      # baja archivos nuevos y actualizados
  python sync.py --curso 159478 --tareas         # baja tareas nuevas: enunciado, adjuntos y tu entrega
  python sync.py --curso 159478 --texto          # genera _Texto/<tema>.md para estudiar
  python sync.py --curso 159478 --todo           # las tres cosas a la vez

Empezar de cero con una asignatura:
  python sync.py --curso 159478 --alta "GESTION FINANCIERA" [--drive-id ID_CARPETA_DRIVE]
  python sync.py --curso 159478 --plan           # propone dónde va cada archivo (editable) sin bajar nada
  python sync.py --curso 159478 --todo           # baja todo siguiendo el plan

Subir a Drive (lo hace Claude con el conector de Google Drive):
  python sync.py --curso 159478 --preparar-subida      # JSON con lo pendiente, su carpeta y su referencia
  python sync.py --curso 159478 --registrar-carpeta "T1/Temario" --drive-id ID
  python sync.py --curso 159478 --marcar-subido "T1/Temario/x.pdf" --drive-id ID
  python sync.py --curso 159478 --importar-mapa ESTRUCTURA_DRIVE_CANVAS.md   # ids de carpetas ya existentes

Cómo detecta que un profesor ha actualizado un archivo aunque conserve el nombre:
  - mismo id con otro tamaño o modified_at, o
  - un id nuevo con el mismo nombre que uno conocido (Canvas reemplaza creando otro id).
  Tras descargarlo compara el SHA-256: si el contenido es idéntico solo cambiaron metadatos.
  La versión anterior se guarda en <espejo>/_sync/versiones/ antes de sobrescribir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import re
import shutil
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from canvas import RAIZ, Canvas, CanvasError, html_a_texto, ids_archivos_en_html, nombre_seguro, preparar_consola

CONFIG = RAIZ / "sync_config.json"
SUBIDA = RAIZ / ".subida"
EXT_TEXTO = {".pdf", ".pptx", ".docx", ".doc", ".xlsx", ".html", ".txt", ".md"}
CARPETA_TEXTO = "_Texto"
LIMITE_DRIVE = int(7.5 * 1024 * 1024)  # límite práctico del conector de Drive


# --------------------------------------------------------------------------
# Utilidades, configuración e índice
# --------------------------------------------------------------------------

def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def clave_nombre(nombre: str) -> str:
    """Nombre normalizado para comparar: NFC, minúsculas, sin ' (1)' de descargas, espacios simples."""
    n = nfc(nombre).lower()
    n = re.sub(r" \(\d+\)(?=\.[^.]+$)", "", n)
    return re.sub(r"\s+", " ", n).strip()


def clave_tarea(nombre: str) -> str:
    """Nombre de tarea comparable: sin acentos, sin mayúsculas ni signos."""
    t = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def rel(base: Path, ruta: Path) -> str:
    return ruta.relative_to(base).as_posix()


def leer_config() -> dict:
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    return {"espejo": str(Path.home() / "Documents" / "Canvas"), "cursos": {}}


def guardar_config(cfg: dict) -> None:
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def cargar_config(curso: int) -> tuple[Path, dict]:
    cfg = leer_config()
    c = cfg["cursos"].get(str(curso))
    if not c:
        raise SystemExit(f"El curso {curso} no está configurado. Dalo de alta con:\n"
                         f'  python sync.py --curso {curso} --alta "NOMBRE CARPETA"')
    return Path(cfg["espejo"]), c


def ruta_indice(espejo: Path, curso: int) -> Path:
    return espejo / "_sync" / f"{curso}.json"


def cargar_indice(espejo: Path, curso: int, cfg_curso: dict) -> dict:
    p = ruta_indice(espejo, curso)
    indice = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"curso": curso}
    for clave, vacio in (("archivos", {}), ("textos", {}), ("drive", {}), ("pendientes", []),
                         ("drive_carpetas", {})):
        indice.setdefault(clave, vacio)
    indice["sin_drive"] = not cfg_curso.get("usar_drive", True)
    if indice["sin_drive"]:
        indice["pendientes"] = []
    if cfg_curso.get("drive_id"):
        indice["drive_carpetas"].setdefault("", cfg_curso["drive_id"])
    if cfg_curso.get("texto_drive_id"):
        indice["drive_carpetas"].setdefault(CARPETA_TEXTO, cfg_curso["texto_drive_id"])
    return indice


def guardar_indice(espejo: Path, curso: int, indice: dict) -> None:
    p = ruta_indice(espejo, curso)
    p.parent.mkdir(parents=True, exist_ok=True)
    indice["actualizado"] = datetime.now().isoformat(timespec="seconds")
    p.write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")


def marcar_pendiente(indice: dict, ruta_rel: str) -> None:
    if indice.get("sin_drive"):
        return
    if ruta_rel not in indice["pendientes"]:
        indice["pendientes"].append(ruta_rel)


# --------------------------------------------------------------------------
# Canvas: archivos, módulos y destino propuesto
# --------------------------------------------------------------------------

def archivos_canvas(cv: Canvas, curso: int) -> list[dict]:
    """Archivos visibles del curso. Si la pestaña Archivos está oculta, los saca de los módulos."""
    try:
        return cv.get_all(f"courses/{curso}/files")
    except CanvasError as e:
        print(f"Aviso: no se pudo listar Archivos ({e}); uso los módulos.", file=sys.stderr)
    salida = []
    for i in sorted(mapa_modulos(cv, curso)["File"]):
        try:
            salida.append(cv.get(f"files/{i}"))
        except CanvasError:
            pass
    return salida


def mapa_modulos(cv: Canvas, curso: int) -> dict[str, dict[int, str]]:
    """{'File': {id: módulo}, 'Assignment': {id: módulo}}"""
    mapa: dict[str, dict[int, str]] = {"File": {}, "Assignment": {}}
    for m in cv.get_all(f"courses/{curso}/modules", {"include[]": ["items"]}, cache=True):
        for it in m.get("items") or []:
            if it.get("type") in mapa:
                mapa[it["type"]][it["content_id"]] = m.get("name", "")
    return mapa


def tema_de(*textos: str) -> str | None:
    for t in textos:
        m = re.search(r"\b(?:tema|unidad|unit|topic|t)\s*\.?\s*(\d{1,2})\b", t or "", re.I)
        if m:
            return f"T{int(m.group(1))}"
    return None


def carpeta_propuesta(nombre: str, modulo: str) -> str:
    """Destino sugerido para un archivo nuevo según el módulo y el nombre."""
    if re.search(r"gu[ií]a docente|gu[ií]a de aprendizaje|programa de la asignatura", f"{modulo} {nombre}", re.I):
        return "00 Guía docente"
    tema = tema_de(modulo, nombre)
    if not tema:
        return "_Sin clasificar"
    if re.search(r"ejercicio|caso|plantilla|actividad|ejemplo|pr[aá]ctic|soluci", nombre, re.I):
        return f"{tema}/Ejercicios"
    if re.search(r"\.(pptx?|pdf)$", nombre, re.I) and re.search(r"tema|presentaci", nombre, re.I):
        return f"{tema}/Temario"
    return f"{tema}/Anexos"


def ruta_plan(espejo: Path, curso: int) -> Path:
    return espejo / "_sync" / f"{curso}_plan.json"


def leer_plan(espejo: Path, curso: int, clave: str) -> dict[str, str]:
    """Destinos del plan editable: clave 'id' para archivos, 'tarea_id' para tareas."""
    p = ruta_plan(espejo, curso)
    if not p.exists():
        return {}
    return {str(e[clave]): e["destino"] for e in json.loads(p.read_text(encoding="utf-8")) if clave in e}


# --------------------------------------------------------------------------
# Comparación de archivos
# --------------------------------------------------------------------------

def inicializar_indice(base: Path, ficheros: list[dict], indice: dict) -> None:
    """Primera vez con una copia local existente: empareja por nombre y tamaño."""
    locales: dict[tuple[str, int], list[Path]] = {}
    if base.exists():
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
        "rutas": sorted({rel(base, r) for r in rutas}),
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


def descargar_archivos(cv: Canvas, espejo: Path, base: Path, curso: int, indice: dict, res: dict,
                       modulos: dict[int, str]) -> None:
    plan = leer_plan(espejo, curso, "id")
    for f in res["nuevos"]:
        destino = plan.get(str(f["id"])) or carpeta_propuesta(f["display_name"], modulos.get(f["id"], ""))
        if destino == "-":  # en el plan, "-" significa "no descargar"
            continue
        ruta = cv.descargar_archivo(f["id"], base / destino)
        indice["archivos"][str(f["id"])] = registro(f, base, [ruta], sha256(ruta))
        marcar_pendiente(indice, rel(base, ruta))
        print(f"  Descargado: {rel(base, ruta)}")
    for f, viejo, _ in res["actualizados"]:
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
                marcar_pendiente(indice, rel(base, r))
            print(f"  ACTUALIZADO: {f['display_name']} (versión anterior en _sync/versiones/)")
        tmp.unlink()
        indice["archivos"][str(f["id"])] = registro(f, base, rutas, huella)


# --------------------------------------------------------------------------
# Tareas: enunciado, adjuntos y mi entrega
# --------------------------------------------------------------------------

def hash_texto(s: str | None) -> str:
    return hashlib.sha256((s or "").encode()).hexdigest()


def carpeta_tarea(nombre: str, modulo: str) -> str:
    tema = tema_de(modulo, nombre)
    corto = nombre_seguro(nombre)[:80].strip(" .")
    return f"{tema}/Tareas/{corto}" if tema else f"Tareas/{corto}"


def escribir_enunciado(cv: Canvas, base: Path, carpeta: Path, a: dict, indice: dict) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    html = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{a['name']}</title></head><body>"
            f"<h1>{a['name']}</h1><p>Vence: {a.get('due_at') or 'sin fecha'}</p>"
            f"{a.get('description') or ''}</body></html>")
    enunciado = carpeta / "Enunciado.html"
    enunciado.write_text(html, encoding="utf-8")
    marcar_pendiente(indice, rel(base, enunciado))
    for fid in ids_archivos_en_html(a.get("description")):
        try:
            ruta = cv.descargar_archivo(fid, carpeta)
            marcar_pendiente(indice, rel(base, ruta))
        except CanvasError as e:
            print(f"    Aviso: adjunto {fid} no disponible ({e})", file=sys.stderr)


def descargar_mi_entrega(cv: Canvas, base: Path, carpeta: Path, a: dict, indice: dict) -> int:
    n = 0
    for adj in (a.get("submission") or {}).get("attachments") or []:
        destino = carpeta / "Mi entrega"
        destino.mkdir(parents=True, exist_ok=True)
        ruta = destino / nombre_seguro(adj.get("display_name") or str(adj["id"]))
        try:
            with cv.s.get(adj["url"], stream=True, timeout=120) as r:
                cv._comprobar(r)
                with open(ruta, "wb") as f:
                    for trozo in r.iter_content(1 << 16):
                        f.write(trozo)
            marcar_pendiente(indice, rel(base, ruta))
            n += 1
        except (CanvasError, KeyError) as e:
            print(f"    Aviso: no se pudo bajar tu entrega {adj.get('display_name')} ({e})", file=sys.stderr)
    return n


def sincronizar_tareas(cv: Canvas, base: Path, curso: int, indice: dict, descargar: bool,
                       plan: dict[str, str] | None = None) -> list[dict]:
    """Devuelve las tareas nuevas con su destino (para el plan)."""
    plan = plan or {}
    asigs = cv.get_all(f"courses/{curso}/assignments", {"include[]": ["submission"]})
    asigs = [a for a in asigs if not a.get("is_quiz_assignment") and "online_quiz" not in (a.get("submission_types") or [])]
    modulos = mapa_modulos(cv, curso)["Assignment"]

    if "tareas" not in indice:
        indice["tareas"] = {}
        enunciados = list(base.rglob("Enunciado.html")) if base.exists() else []
        if enunciados:
            # Copia local previa: se registran las tareas actuales sin crear carpetas duplicadas.
            candidatas = {p.parent for p in enunciados} | {
                d for d in base.rglob("*") if d.is_dir() and d.name != "Mi entrega"
                and (d.parent.name == "Tareas" or d.name.startswith("Canvas - "))}
            carpetas = {re.sub(r"^canvas ", "", clave_tarea(d.name)): d for d in candidatas}

            def localizar(nombre: str) -> Path | None:
                k = clave_tarea(nombre)
                if k in carpetas:
                    return carpetas[k]
                parecidas = [d for ck, d in carpetas.items() if len(ck) >= 8 and (ck in k or k in ck)]
                return parecidas[0] if len(parecidas) == 1 else None

            for a in asigs:
                c = localizar(a["name"])
                indice["tareas"][str(a["id"])] = {"nombre": a["name"], "desc": hash_texto(a.get("description")),
                                                  "carpeta": rel(base, c) if c else None}
            print(f"\nTareas: {len(asigs)} registradas como ya existentes en la copia local "
                  f"({sum(1 for t in indice['tareas'].values() if t['carpeta'])} con carpeta localizada).")
            for t in indice["tareas"].values():
                if not t["carpeta"]:
                    print(f"    ? {t['nombre']}: sin carpeta local. Si no la tienes, bórrala del índice "
                          f"(clave 'tareas') y vuelve a ejecutar --plan para descargarla.")
            return []

    nuevas = [a for a in asigs if str(a["id"]) not in indice["tareas"]]
    cambiadas = [a for a in asigs if str(a["id"]) in indice["tareas"]
                 and indice["tareas"][str(a["id"])]["desc"] != hash_texto(a.get("description"))]
    print(f"\nTareas: {len(asigs)} en Canvas · nuevas {len(nuevas)} · enunciado cambiado {len(cambiadas)}")
    destinos = {str(a["id"]): plan.get(str(a["id"])) or carpeta_tarea(a["name"], modulos.get(a["id"], ""))
                for a in nuevas}
    for a in nuevas:
        print(f"    + {a['name']}  (vence {(a.get('due_at') or 'sin fecha')[:10]}) -> {destinos[str(a['id'])]}/")
    for a in cambiadas:
        print(f"    * {a['name']}  (el profesor ha editado el enunciado)")
    resumen = [{"tarea_id": a["id"], "nombre": a["name"], "destino": destinos[str(a["id"])]} for a in nuevas]
    if not descargar:
        return resumen
    for a in nuevas:
        sub = destinos[str(a["id"])]
        if sub == "-":
            indice["tareas"][str(a["id"])] = {"nombre": a["name"], "desc": hash_texto(a.get("description")),
                                              "carpeta": None}
            continue
        carpeta = base / sub
        escribir_enunciado(cv, base, carpeta, a, indice)
        n = descargar_mi_entrega(cv, base, carpeta, a, indice)
        indice["tareas"][str(a["id"])] = {"nombre": a["name"], "desc": hash_texto(a.get("description")),
                                          "carpeta": sub}
        print(f"  Tarea descargada: {sub}/" + (f" (+{n} archivo(s) de tu entrega)" if n else ""))
    for a in cambiadas:
        t = indice["tareas"][str(a["id"])]
        if t.get("carpeta"):
            escribir_enunciado(cv, base, base / t["carpeta"], a, indice)
            print(f"  Enunciado actualizado: {t['carpeta']}/Enunciado.html")
        t["desc"] = hash_texto(a.get("description"))
    return resumen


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
        r = p.relative_to(base)
        if (p.is_file() and p.suffix.lower() in EXT_TEXTO and len(r.parts) > 1
                and r.parts[0] != CARPETA_TEXTO and "Mi entrega" not in r.parts):
            grupos.setdefault(r.parts[0], []).append(p)
    destino = base / CARPETA_TEXTO
    destino.mkdir(parents=True, exist_ok=True)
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
            rr = rel(base, r)
            huella = sha256(r)
            if huella in vistos:
                partes += [f"## {rr}", "", f"(Idéntico a {vistos[huella]})", ""]
                continue
            vistos[huella] = rr
            partes += [f"## {rr}", "", texto_de(r) or "(sin texto)", ""]
        salida.write_text("\n".join(partes), encoding="utf-8")
        indice["textos"][grupo] = firma
        marcar_pendiente(indice, rel(base, salida))
        generados.append(salida)
    return generados


# --------------------------------------------------------------------------
# Drive: preparar la subida y llevar la cuenta de carpetas y archivos
# --------------------------------------------------------------------------

def preparar_subida(base: Path, indice: dict) -> list[dict]:
    """Copia lo pendiente a .subida/ (el conector solo envía archivos del proyecto) y describe cada subida."""
    if SUBIDA.exists():
        shutil.rmtree(SUBIDA)
    SUBIDA.mkdir()
    salida = []
    for i, ruta_rel in enumerate(list(indice["pendientes"])):
        ruta = base / ruta_rel
        if not ruta.exists():
            indice["pendientes"].remove(ruta_rel)
            continue
        carpeta = ruta_rel.rsplit("/", 1)[0] if "/" in ruta_rel else ""
        tam = ruta.stat().st_size
        entrada = {
            "ruta": ruta_rel,
            "titulo": ruta.name,
            "carpeta": carpeta,
            "carpeta_drive_id": indice["drive_carpetas"].get(carpeta),
            "tamano": tam,
            "mime": mimetypes.guess_type(ruta.name)[0] or "application/octet-stream",
            "drive_id_anterior": indice["drive"].get(ruta_rel),
        }
        if tam > LIMITE_DRIVE:
            entrada["demasiado_grande"] = True
        else:
            copia = SUBIDA / f"{i:03d}{ruta.suffix}"
            shutil.copy2(ruta, copia)
            entrada["referencia"] = f"sha256:{sha256(copia)}:{copia.as_posix()}"
        salida.append(entrada)
    return salida


def carpetas_sin_id(indice: dict, entradas: list[dict]) -> list[str]:
    """Rutas de carpeta (y sus padres) que faltan en Drive, de arriba abajo."""
    faltan = set()
    for e in entradas:
        partes = e["carpeta"].split("/") if e["carpeta"] else []
        for n in range(1, len(partes) + 1):
            c = "/".join(partes[:n])
            if c not in indice["drive_carpetas"]:
                faltan.add(c)
    return sorted(faltan, key=lambda c: (c.count("/"), c))


def importar_mapa(md: Path, carpeta_curso: str, indice: dict) -> int:
    """Lee los ids de carpetas de Drive de un mapa como ESTRUCTURA_DRIVE_CANVAS.md."""
    texto = md.read_text(encoding="utf-8")
    m = re.search(rf"<b>{re.escape(carpeta_curso)}</b>.*?</details>", texto, re.S)
    if not m:
        return 0
    n = 0
    for ruta, id_ in re.findall(r"\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|", m.group(0)):
        indice["drive_carpetas"][ruta.replace("\\_", "_")] = id_.replace("\\_", "_")
        n += 1
    return n


# --------------------------------------------------------------------------
# Programa
# --------------------------------------------------------------------------

def main() -> int:
    preparar_consola()
    ap = argparse.ArgumentParser(description="Sincronizar material de Canvas con la copia local y Drive")
    ap.add_argument("--curso", type=int, required=True)
    ap.add_argument("--alta", metavar="CARPETA", help="da de alta el curso con ese nombre de carpeta")
    ap.add_argument("--espejo", help="con --alta: carpeta local raíz (por defecto Documentos/Canvas)")
    ap.add_argument("--sin-drive", action="store_true", help="con --alta: solo copia local, sin Google Drive")
    ap.add_argument("--con-drive", action="store_true", help="con --alta: activa Drive en un curso ya dado de alta")
    ap.add_argument("--plan", action="store_true", help="propone el destino de cada archivo nuevo sin bajar nada")
    ap.add_argument("--descargar", action="store_true", help="baja archivos nuevos y actualizados")
    ap.add_argument("--tareas", action="store_true", help="baja tareas nuevas (enunciado, adjuntos, tu entrega)")
    ap.add_argument("--texto", action="store_true", help="genera los .md de texto por tema")
    ap.add_argument("--todo", action="store_true", help="--descargar + --tareas + --texto")
    ap.add_argument("--pendientes-drive", action="store_true", help="lista lo pendiente de subir a Drive")
    ap.add_argument("--preparar-subida", action="store_true", help="prepara la subida y la describe en JSON")
    ap.add_argument("--registrar-carpeta", metavar="RUTA", help="guarda el id de Drive de una carpeta")
    ap.add_argument("--marcar-subido", metavar="RUTA", help="ruta relativa ya subida a Drive")
    ap.add_argument("--drive-id", help="id de Drive (con --alta, --registrar-carpeta o --marcar-subido)")
    ap.add_argument("--importar-mapa", metavar="MD", help="importa ids de carpetas de Drive de un mapa .md")
    a = ap.parse_args()
    if a.todo:
        a.descargar = a.tareas = a.texto = True

    if a.alta:
        cfg = leer_config()
        if a.espejo:
            cfg["espejo"] = a.espejo
        curso = cfg["cursos"].get(str(a.curso), {})
        curso["carpeta"] = a.alta
        if a.drive_id:
            curso["drive_id"] = a.drive_id
        if a.sin_drive:
            curso["usar_drive"] = False
        if a.con_drive:
            curso.pop("usar_drive", None)
        cfg["cursos"][str(a.curso)] = curso
        guardar_config(cfg)
        print(f"Curso {a.curso} dado de alta: {Path(cfg['espejo']) / a.alta}"
              + (" (solo local, sin Drive)" if curso.get("usar_drive") is False else ""))
        return 0

    espejo, cfg = cargar_config(a.curso)
    base = espejo / cfg["carpeta"]
    indice = cargar_indice(espejo, a.curso, cfg)

    # -- operaciones de registro (no hablan con Canvas) ----------------------
    if a.registrar_carpeta is not None and a.drive_id:
        indice["drive_carpetas"][a.registrar_carpeta.strip("/")] = a.drive_id
        guardar_indice(espejo, a.curso, indice)
        print(f"Carpeta registrada: {a.registrar_carpeta or '(raíz)'} -> {a.drive_id}")
        return 0
    if a.marcar_subido:
        r = a.marcar_subido.replace("\\", "/")
        indice["drive"][r] = a.drive_id or "subido"
        if r in indice["pendientes"]:
            indice["pendientes"].remove(r)
        guardar_indice(espejo, a.curso, indice)
        print(f"Marcado como subido: {r}")
        return 0
    if a.importar_mapa:
        n = importar_mapa(Path(a.importar_mapa), cfg["carpeta"], indice)
        guardar_indice(espejo, a.curso, indice)
        print(f"Importados {n} ids de carpetas de Drive para {cfg['carpeta']}.")
        return 0
    if a.preparar_subida and indice["sin_drive"]:
        print("Este curso está configurado sin Drive: todo queda en la copia local.")
        return 0
    if a.preparar_subida:
        entradas = preparar_subida(base, indice)
        guardar_indice(espejo, a.curso, indice)
        print(json.dumps({"carpetas_a_crear": carpetas_sin_id(indice, entradas),
                          "raiz_drive_id": indice["drive_carpetas"].get(""),
                          "archivos": entradas}, ensure_ascii=False, indent=1))
        return 0

    # -- sincronización con Canvas -----------------------------------------
    try:
        cv = Canvas()
        ficheros = archivos_canvas(cv, a.curso)
        if not indice["archivos"]:
            if base.exists() and any(base.iterdir()):
                print("Primera sincronización: emparejando con la copia local por nombre y tamaño...")
            inicializar_indice(base, ficheros, indice)
        res = comparar(ficheros, indice)
        modulos = mapa_modulos(cv, a.curso)["File"]

        print(f"\n{cfg['carpeta']} (curso {a.curso}): {len(ficheros)} archivos en Canvas")
        print(f"  Sin cambios:   {len(res['sin_cambios'])}")
        print(f"  Nuevos:        {len(res['nuevos'])}")
        for f in res["nuevos"]:
            dest = carpeta_propuesta(f["display_name"], modulos.get(f["id"], ""))
            print(f"    + {f['display_name']}  ({(f.get('size') or 0) // 1024} KB, subido "
                  f"{(f.get('created_at') or '')[:10]}) -> {dest}/")
        print(f"  Actualizados:  {len(res['actualizados'])}")
        for f, _, motivo in res["actualizados"]:
            print(f"    * {f['display_name']}  ({motivo}; modificado {(f.get('modified_at') or '')[:10]})")
        print(f"  Retirados de Canvas: {len(res['retirados'])}")
        for r in res["retirados"]:
            print(f"    - {r['nombre']}  (se conserva la copia local)")

        if a.descargar:
            base.mkdir(parents=True, exist_ok=True)
            descargar_archivos(cv, espejo, base, a.curso, indice, res, modulos)
        if a.tareas or a.plan:
            tareas_nuevas = sincronizar_tareas(cv, base, a.curso, indice, descargar=a.tareas,
                                               plan=leer_plan(espejo, a.curso, "tarea_id"))
        if a.plan:
            plan = [{"id": f["id"], "nombre": f["display_name"], "modulo": modulos.get(f["id"], ""),
                     "destino": carpeta_propuesta(f["display_name"], modulos.get(f["id"], ""))}
                    for f in res["nuevos"]] + tareas_nuevas
            ruta_plan(espejo, a.curso).parent.mkdir(parents=True, exist_ok=True)
            ruta_plan(espejo, a.curso).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"\nPlan guardado en {ruta_plan(espejo, a.curso)}")
            print('Edita "destino" si algo no encaja ("-" = no descargar) y luego usa --descargar o --todo.')
        elif (a.descargar or a.tareas) and ruta_plan(espejo, a.curso).exists():
            ruta_plan(espejo, a.curso).unlink()  # plan ya aplicado
    except CanvasError as e:
        guardar_indice(espejo, a.curso, indice)
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if a.texto and base.exists():
        generados = generar_textos(base, indice)
        print(f"\nTextos: {len(generados)} regenerado(s) en {base / CARPETA_TEXTO}")
        for g in generados:
            print(f"  {g.name}  ({g.stat().st_size // 1024} KB)")

    guardar_indice(espejo, a.curso, indice)
    print(f"\nCopia local: {base}")

    if not indice["sin_drive"] and (indice["pendientes"] or a.pendientes_drive):
        print(f"\nPendiente de subir a Drive: {len(indice['pendientes'])}")
        for p in indice["pendientes"][:50]:
            print(f"  {p}")
        if len(indice["pendientes"]) > 50:
            print(f"  … y {len(indice['pendientes']) - 50} más")
    return 0


if __name__ == "__main__":
    sys.exit(main())
