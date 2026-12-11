"""Cliente mínimo de la API REST de Canvas y operaciones comunes.

Lo usan los scripts de línea de comandos (buscar.py, descargar.py, entregar.py)
y el servidor MCP (mcp_server.py). Lee CANVAS_BASE_URL y CANVAS_TOKEN de .env.
"""
from __future__ import annotations

import mimetypes
import os
import re
import sys
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent
load_dotenv(RAIZ / ".env")

MENSAJES_HTTP = {
    400: "Petición incorrecta.",
    401: "Token no válido o caducado. Crea uno nuevo en Canvas > Cuenta > Configuración > Tokens de acceso aprobados.",
    403: "Sin permiso para esta acción (la tarea puede estar bloqueada o el token no tiene acceso).",
    404: "No encontrado: revisa course_id, assignment_id o file_id.",
    422: "Canvas rechazó la petición (tipo de entrega no permitido, tarea cerrada o datos no válidos).",
}


class CanvasError(Exception):
    """Error con mensaje legible para el alumno."""


def preparar_consola() -> None:
    """Evita errores de codificación al imprimir en la consola de Windows."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


# --------------------------------------------------------------------------
# Cliente HTTP
# --------------------------------------------------------------------------

class Canvas:
    def __init__(self, base_url: str | None = None, token: str | None = None,
                 cache_ttl: int = 3600):
        base_url = base_url or os.getenv("CANVAS_BASE_URL")
        token = token or os.getenv("CANVAS_TOKEN")
        if not base_url or not token:
            raise CanvasError(
                "Faltan CANVAS_BASE_URL o CANVAS_TOKEN. Copia .env.example a .env "
                f"en {RAIZ} y rellena el token."
            )
        self.base = base_url.rstrip("/")
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}",
                               "Accept": "application/json"})
        self.timeout = 30
        self.cache_ttl = cache_ttl
        self._cache: dict[tuple, tuple[float, Any]] = {}

    # -- utilidades internas ------------------------------------------------
    def _url(self, ruta: str) -> str:
        if ruta.startswith("http://") or ruta.startswith("https://"):
            return ruta
        return f"{self.base}/api/v1/{ruta.lstrip('/')}"

    def _comprobar(self, r: requests.Response) -> None:
        if r.status_code >= 400:
            detalle = ""
            try:
                j = r.json()
                errores = j.get("errors") if isinstance(j, dict) else None
                if isinstance(errores, list):
                    detalle = "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e)
                                        for e in errores)
                elif errores:
                    detalle = str(errores)
                elif isinstance(j, dict) and j.get("message"):
                    detalle = str(j["message"])
            except ValueError:
                detalle = r.text[:200]
            raise CanvasError(
                f"HTTP {r.status_code} en {r.request.method} {r.url.split('?')[0]}: "
                f"{MENSAJES_HTTP.get(r.status_code, '')} {detalle}".strip()
            )
        # Respetar el límite de peticiones de Canvas.
        restante = r.headers.get("X-Rate-Limit-Remaining")
        try:
            if restante is not None and float(restante) < 100:
                time.sleep(1.5)
        except ValueError:
            pass

    def _leer_cache(self, clave):
        hit = self._cache.get(clave)
        if hit and time.time() - hit[0] < self.cache_ttl:
            return hit[1]
        return None

    # -- verbos -------------------------------------------------------------
    def get(self, ruta: str, params: dict | None = None, cache: bool = False) -> Any:
        clave = ("get", ruta, repr(sorted((params or {}).items())))
        if cache and (hit := self._leer_cache(clave)) is not None:
            return hit
        r = self.s.get(self._url(ruta), params=params, timeout=self.timeout)
        self._comprobar(r)
        datos = r.json()
        if cache:
            self._cache[clave] = (time.time(), datos)
        return datos

    def get_all(self, ruta: str, params: dict | None = None, cache: bool = False,
                limite: int = 2000) -> list:
        """GET paginado siguiendo la cabecera Link (per_page=100)."""
        params = dict(params or {})
        params.setdefault("per_page", 100)
        clave = ("get_all", ruta, repr(sorted(params.items())))
        if cache and (hit := self._leer_cache(clave)) is not None:
            return hit
        resultado: list = []
        url: str | None = self._url(ruta)
        primera = True
        while url and len(resultado) < limite:
            r = self.s.get(url, params=params if primera else None, timeout=self.timeout)
            self._comprobar(r)
            pagina = r.json()
            if isinstance(pagina, dict):  # algunos endpoints envuelven la lista
                pagina = next((v for v in pagina.values() if isinstance(v, list)), [])
            resultado.extend(pagina)
            url = r.links.get("next", {}).get("url")
            primera = False
        if cache:
            self._cache[clave] = (time.time(), resultado)
        return resultado

    def post(self, ruta: str, data: dict | list | None = None) -> Any:
        r = self.s.post(self._url(ruta), data=data, timeout=self.timeout)
        self._comprobar(r)
        return r.json() if r.content else {}

    # -- archivos -----------------------------------------------------------
    def info_archivo(self, file_id: int | str) -> dict:
        return self.get(f"files/{file_id}", cache=True)

    def descargar_archivo(self, file_id: int | str, carpeta: str | Path) -> Path:
        info = self.info_archivo(file_id)
        if not info.get("url"):
            raise CanvasError(f"El archivo {file_id} no tiene URL de descarga (¿bloqueado?).")
        carpeta = Path(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / nombre_seguro(info.get("display_name") or info.get("filename") or str(file_id))
        # requests quita la cabecera Authorization si la descarga redirige a otro dominio.
        with self.s.get(info["url"], stream=True, timeout=120) as r:
            self._comprobar(r)
            with open(destino, "wb") as f:
                for trozo in r.iter_content(1 << 16):
                    f.write(trozo)
        return destino

    def subir_archivo_entrega(self, course_id: int | str, assignment_id: int | str,
                              ruta: str | Path) -> dict:
        """Pasos 5.1 y 5.2: pide hueco de subida y sube el archivo. Devuelve el JSON del archivo."""
        ruta = Path(ruta)
        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        hueco = self.post(
            f"courses/{course_id}/assignments/{assignment_id}/submissions/self/files",
            data={"name": ruta.name, "size": ruta.stat().st_size, "content_type": tipo,
                  "on_duplicate": "rename"},
        )
        upload_url, upload_params = hueco["upload_url"], hueco.get("upload_params", {})
        # La subida va sin token: el upload_url ya lleva su propia firma.
        with open(ruta, "rb") as f:
            r = requests.post(upload_url, data=upload_params,
                              files={"file": (ruta.name, f, tipo)},
                              allow_redirects=False, timeout=300)
        if r.status_code in (301, 302, 303, 307, 308):
            return self.get(r.headers["Location"])
        self._comprobar(r)
        datos = r.json() if r.content else {}
        if isinstance(datos, dict) and "id" in datos:
            return datos
        ubicacion = (datos.get("location") if isinstance(datos, dict) else None) or r.headers.get("Location")
        if ubicacion:
            return self.get(ubicacion)
        raise CanvasError(f"Respuesta inesperada al subir el archivo (HTTP {r.status_code}).")


# --------------------------------------------------------------------------
# Utilidades de texto
# --------------------------------------------------------------------------

class _ExtractorTexto(HTMLParser):
    BLOQUES = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol"}

    def __init__(self):
        super().__init__()
        self.partes: list[str] = []
        self.enlaces: list[tuple[str, str]] = []
        self._href: str | None = None
        self._texto_enlace: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOQUES:
            self.partes.append("\n")
        if tag == "li":
            self.partes.append("- ")
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._texto_enlace = []

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            texto = "".join(self._texto_enlace).strip()
            self.enlaces.append((texto, self._href))
            self.partes.append(f" ({self._href})")
            self._href = None
        if tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_data(self, data):
        self.partes.append(data)
        if self._href is not None:
            self._texto_enlace.append(data)


def html_a_texto(html: str | None) -> str:
    if not html:
        return ""
    p = _ExtractorTexto()
    p.feed(html)
    texto = "".join(p.partes)
    texto = re.sub(r"[ \t\xa0]+", " ", texto)
    texto = re.sub(r"\n\s*\n+", "\n\n", texto)
    return texto.strip()


def ids_archivos_en_html(html: str | None) -> list[int]:
    """Ids de archivos de Canvas enlazados en un HTML (/files/123, /files/123/download...)."""
    vistos: list[int] = []
    for m in re.finditer(r"/files/(\d+)", html or ""):
        i = int(m.group(1))
        if i not in vistos:
            vistos.append(i)
    return vistos


def nombre_seguro(nombre: str) -> str:
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nombre).strip(" .")
    return nombre or "archivo"


def slug(texto: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t or "tarea"


def fecha_local(iso: str | None) -> str:
    if not iso:
        return "sin fecha"
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return iso


# --------------------------------------------------------------------------
# Operaciones de alto nivel (compartidas por CLI y MCP)
# --------------------------------------------------------------------------

def ver_tarea(cv: Canvas, course_id, assignment_id) -> dict:
    a = cv.get(f"courses/{course_id}/assignments/{assignment_id}",
               params={"include[]": ["submission", "rubric"]})
    sub = a.get("submission") or {}
    return {
        "id": a["id"],
        "curso": a.get("course_id", course_id),
        "nombre": a.get("name"),
        "vence": a.get("due_at"),
        "vence_local": fecha_local(a.get("due_at")),
        "cierra": a.get("lock_at"),
        "bloqueada": bool(a.get("locked_for_user")),
        "motivo_bloqueo": a.get("lock_explanation"),
        "tipos_entrega": a.get("submission_types", []),
        "extensiones_permitidas": a.get("allowed_extensions") or [],
        "puntos": a.get("points_possible"),
        "estado_entrega": sub.get("workflow_state", "unsubmitted"),
        "entregada_en": sub.get("submitted_at"),
        "nota": sub.get("grade"),
        "enunciado": html_a_texto(a.get("description")),
        "archivos_enunciado": ids_archivos_en_html(a.get("description")),
        "rubrica": [
            {"criterio": c.get("description"), "puntos": c.get("points"),
             "detalle": c.get("long_description")}
            for c in (a.get("rubric") or [])
        ],
        "url": a.get("html_url"),
    }


def plan_entrega(cv: Canvas, course_id, assignment_id, ruta: str | Path) -> dict:
    """Comprueba que la entrega es posible sin hacer ninguna petición POST."""
    ruta = Path(ruta)
    tarea = ver_tarea(cv, course_id, assignment_id)
    problemas = []
    if not ruta.is_file():
        problemas.append(f"No existe el archivo {ruta}")
    if "online_upload" not in tarea["tipos_entrega"]:
        problemas.append(f"La tarea no admite subir archivos (tipos: {', '.join(tarea['tipos_entrega']) or 'ninguno'})")
    ext = ruta.suffix.lstrip(".").lower()
    permitidas = [e.lower().lstrip(".") for e in tarea["extensiones_permitidas"]]
    if permitidas and ext not in permitidas:
        problemas.append(f"Extensión .{ext} no permitida (permitidas: {', '.join(permitidas)})")
    if tarea["bloqueada"]:
        problemas.append(f"La tarea está bloqueada: {tarea['motivo_bloqueo'] or 'sin motivo indicado'}")
    return {
        "tarea": tarea["nombre"],
        "curso": course_id,
        "assignment_id": assignment_id,
        "archivo": str(ruta.resolve()) if ruta.exists() else str(ruta),
        "tamano": ruta.stat().st_size if ruta.is_file() else None,
        "vence": tarea["vence_local"],
        "estado_actual": tarea["estado_entrega"],
        "ya_entregada_en": tarea["entregada_en"],
        "problemas": problemas,
        "se_puede_entregar": not problemas,
    }


def entregar(cv: Canvas, course_id, assignment_id, ruta: str | Path) -> dict:
    """Pasos 5 y 6: sube, crea la entrega y la verifica. Solo llamar tras el 'sí' del alumno."""
    plan = plan_entrega(cv, course_id, assignment_id, ruta)
    if not plan["se_puede_entregar"]:
        raise CanvasError("No se puede entregar: " + " | ".join(plan["problemas"]))
    archivo = cv.subir_archivo_entrega(course_id, assignment_id, ruta)
    cv.post(
        f"courses/{course_id}/assignments/{assignment_id}/submissions",
        data={"submission[submission_type]": "online_upload",
              "submission[file_ids][]": [archivo["id"]]},
    )
    return verificar_entrega(cv, course_id, assignment_id, Path(ruta), archivo["id"])


def carpeta_actividad(ruta: str | Path) -> Path | None:
    """Subcarpeta de actividades/ que contiene el archivo, o None si está fuera de actividades/."""
    base = (RAIZ / "actividades").resolve()
    try:
        relativa = Path(ruta).resolve().relative_to(base)
    except ValueError:
        return None
    return base / relativa.parts[0] if len(relativa.parts) > 1 else None


def borrar_carpeta_actividad(ruta: str | Path) -> str:
    """Borra la carpeta de trabajo de una actividad ya entregada. Nunca toca nada fuera de actividades/."""
    import shutil
    carpeta = carpeta_actividad(ruta)
    if carpeta is None:
        return "El archivo no está en actividades/: no se borra nada."
    try:
        shutil.rmtree(carpeta)
    except OSError as e:
        return f"No se pudo borrar {carpeta} ({e}). ¿Está abierto en Excel? Ciérralo y bórrala a mano."
    return f"Carpeta de trabajo borrada: {carpeta}"


def verificar_entrega(cv: Canvas, course_id, assignment_id, ruta: Path | None = None,
                      file_id: int | None = None) -> dict:
    sub = cv.get(f"courses/{course_id}/assignments/{assignment_id}/submissions/self")
    adjuntos = [{"id": a.get("id"), "nombre": a.get("display_name"), "tamano": a.get("size")}
                for a in sub.get("attachments") or []]
    ok = sub.get("workflow_state") in ("submitted", "pending_review", "graded") and bool(sub.get("submitted_at"))
    if file_id is not None:
        ok = ok and any(a["id"] == file_id for a in adjuntos)
    if ruta is not None and ruta.is_file():
        ok = ok and any(a["tamano"] == ruta.stat().st_size for a in adjuntos)
    return {
        "correcta": ok,
        "estado": sub.get("workflow_state"),
        "entregada_en": sub.get("submitted_at"),
        "entregada_en_local": fecha_local(sub.get("submitted_at")),
        "intento": sub.get("attempt"),
        "adjuntos": adjuntos,
    }
