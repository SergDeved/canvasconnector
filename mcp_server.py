"""Servidor MCP local de Canvas (stdio).

Da a Claude herramientas nativas para consultar el campus sin navegar por el HTML.
Todas son de solo lectura salvo `entregar`, que sin confirmado=True solo hace un ensayo.

Registro en Claude Code:
  claude mcp add canvas -- E:\\canvasconnector\\.venv\\Scripts\\python.exe E:\\canvasconnector\\mcp_server.py
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

import canvas
from canvas import Canvas, CanvasError, html_a_texto

INSTRUCCIONES = """Herramientas para el campus Canvas del alumno.
- Nada se envía en nombre del alumno sin su 'sí' explícito en la conversación: llama a
  `entregar` primero sin confirmado (ensayo), enséñale el plan y solo después repite con
  confirmado=True.
- No automatices cuestionarios ni exámenes (quizzes): quedan fuera del alcance.
- Las fechas vienen en UTC (ISO 8601); los campos *_local están en la hora del PC."""

app = MCPServer("canvas", instructions=INSTRUCCIONES)
SOLO_LECTURA = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
_cliente: Canvas | None = None


def cv() -> Canvas:
    global _cliente
    if _cliente is None:
        _cliente = Canvas()
    return _cliente


@app.tool(annotations=SOLO_LECTURA)
def listar_cursos() -> list[dict]:
    """Cursos activos del alumno con su id."""
    return [{"id": c["id"], "nombre": c.get("name"), "codigo": c.get("course_code")}
            for c in cv().get_all("courses", {"enrollment_state": "active"}, cache=True)
            if c.get("name")]


@app.tool(annotations=SOLO_LECTURA)
def tareas_pendientes(dias: int = 30) -> list[dict]:
    """Tareas, cuestionarios y foros de todas las asignaturas que vencen en los próximos `dias` y no están entregados."""
    hoy = date.today()
    items = cv().get_all("planner/items", {"start_date": hoy.isoformat(),
                                           "end_date": (hoy + timedelta(days=dias)).isoformat()})
    salida = []
    for it in items:
        subs = it.get("submissions") or {}
        if isinstance(subs, dict) and subs.get("submitted"):
            continue
        p = it.get("plannable") or {}
        salida.append({
            "tipo": it.get("plannable_type"),
            "curso": it.get("course_id"),
            "id": it.get("plannable_id"),
            "titulo": p.get("title") or p.get("name"),
            "vence": it.get("plannable_date"),
            "vence_local": canvas.fecha_local(it.get("plannable_date")),
            "url": it.get("html_url"),
        })
    return salida


@app.tool(annotations=SOLO_LECTURA)
def ver_tarea(course_id: int, assignment_id: int) -> dict:
    """Enunciado (texto), rúbrica, adjuntos (file ids), extensiones permitidas y estado de mi entrega."""
    return canvas.ver_tarea(cv(), course_id, assignment_id)


@app.tool(annotations=SOLO_LECTURA)
def listar_tareas(course_id: int, texto: str = "", solo_pendientes: bool = False) -> list[dict]:
    """Tareas de un curso, opcionalmente filtradas por nombre."""
    params = {"include[]": ["submission"], "order_by": "due_at"}
    if texto:
        params["search_term"] = texto
    salida = []
    for a in cv().get_all(f"courses/{course_id}/assignments", params):
        estado = (a.get("submission") or {}).get("workflow_state", "unsubmitted")
        if solo_pendientes and estado != "unsubmitted":
            continue
        salida.append({"id": a["id"], "nombre": a.get("name"), "vence": a.get("due_at"),
                       "estado": estado, "tipos_entrega": a.get("submission_types")})
    return salida


@app.tool(annotations=SOLO_LECTURA)
def listar_modulos(course_id: int) -> list[dict]:
    """Estructura del curso: módulos y sus elementos (archivos, páginas, tareas)."""
    mods = cv().get_all(f"courses/{course_id}/modules", {"include[]": ["items"]}, cache=True)
    return [{
        "id": m["id"], "nombre": m.get("name"),
        "elementos": [{"tipo": i.get("type"), "titulo": i.get("title"),
                       "content_id": i.get("content_id"), "page_url": i.get("page_url"),
                       "url": i.get("html_url")} for i in m.get("items") or []],
    } for m in mods]


@app.tool(annotations=SOLO_LECTURA)
def buscar_archivos(course_id: int, texto: str) -> list[dict]:
    """Busca archivos del curso por nombre (mínimo 2 caracteres)."""
    archivos = cv().get_all(f"courses/{course_id}/files", {"search_term": texto}, cache=True)
    return [{"id": f["id"], "nombre": f.get("display_name"), "tamano": f.get("size"),
             "tipo": f.get("content-type"), "actualizado": f.get("updated_at")} for f in archivos]


@app.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True))
def descargar_archivo(file_id: int, carpeta: str = "") -> str:
    """Descarga un archivo de Canvas a una carpeta local (por defecto descargas/). Devuelve la ruta."""
    destino = Path(carpeta) if carpeta else canvas.RAIZ / "descargas"
    return str(cv().descargar_archivo(file_id, destino))


@app.tool(annotations=SOLO_LECTURA)
def leer_pagina(course_id: int, page_url: str) -> dict:
    """Contenido de una página del curso como texto (page_url sale de listar_modulos)."""
    p = cv().get(f"courses/{course_id}/pages/{page_url}", cache=True)
    return {"titulo": p.get("title"), "actualizada": p.get("updated_at"),
            "texto": html_a_texto(p.get("body")), "archivos": canvas.ids_archivos_en_html(p.get("body"))}


@app.tool(annotations=SOLO_LECTURA)
def anuncios(course_id: int, dias: int = 30) -> list[dict]:
    """Avisos del profesor de los últimos `dias`."""
    hoy = date.today()
    items = cv().get_all("announcements", {"context_codes[]": [f"course_{course_id}"],
                                           "start_date": (hoy - timedelta(days=dias)).isoformat(),
                                           "end_date": (hoy + timedelta(days=1)).isoformat()})
    return [{"titulo": a.get("title"), "fecha": a.get("posted_at"),
             "autor": (a.get("author") or {}).get("display_name"),
             "texto": html_a_texto(a.get("message"))} for a in items]


@app.tool(annotations=SOLO_LECTURA)
def notas_y_feedback(course_id: int) -> list[dict]:
    """Notas, comentarios del profesor y evaluación por rúbrica de mis entregas en un curso."""
    subs = cv().get_all(f"courses/{course_id}/students/submissions",
                        {"include[]":["submission_comments", "rubric_assessment", "assignment"]})
    salida = []
    for s in subs:
        if not s.get("submitted_at") and s.get("grade") is None:
            continue
        a = s.get("assignment") or {}
        salida.append({
            "tarea": a.get("name"), "assignment_id": s.get("assignment_id"),
            "nota": s.get("grade"), "puntos": s.get("score"), "sobre": a.get("points_possible"),
            "estado": s.get("workflow_state"),
            "comentarios": [{"autor": c.get("author_name"), "texto": c.get("comment")}
                            for c in s.get("submission_comments") or []],
            "rubrica": s.get("rubric_assessment"),
        })
    return salida


@app.tool(annotations=SOLO_LECTURA)
def calendario(course_id: int, dias: int = 120) -> list[dict]:
    """Eventos del calendario del curso (exámenes, sesiones) en los próximos `dias`."""
    hoy = date.today()
    eventos = cv().get_all("calendar_events", {"context_codes[]": [f"course_{course_id}"],
                                               "type": "event",
                                               "start_date": hoy.isoformat(),
                                               "end_date": (hoy + timedelta(days=dias)).isoformat()})
    return [{"titulo": e.get("title"), "inicio": e.get("start_at"),
             "inicio_local": canvas.fecha_local(e.get("start_at")), "fin": e.get("end_at"),
             "lugar": e.get("location_name"), "descripcion": html_a_texto(e.get("description"))}
            for e in eventos]


@app.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                                      idempotentHint=False, openWorldHint=True))
def entregar(course_id: int, assignment_id: int, archivo: str, confirmado: bool = False,
             conservar: bool = False) -> dict:
    """Entrega un archivo local en una tarea. REQUIERE el 'sí' explícito del alumno.

    Sin confirmado=True solo devuelve el plan (ensayo) y no envía nada. Usa confirmado=True
    únicamente después de que el alumno haya revisado el archivo y dicho que se entregue.
    Si la entrega queda verificada, borra su carpeta de actividades/ salvo con conservar=True.
    """
    if not confirmado:
        plan = canvas.plan_entrega(cv(), course_id, assignment_id, archivo)
        plan["modo"] = "ensayo: no se ha enviado nada"
        return plan
    resultado = canvas.entregar(cv(), course_id, assignment_id, archivo)
    resultado["modo"] = "entregado"
    if resultado["correcta"] and not conservar:
        resultado["limpieza"] = canvas.borrar_carpeta_actividad(archivo)
    return resultado


if __name__ == "__main__":
    try:
        app.run()
    except CanvasError as e:  # pragma: no cover
        raise SystemExit(str(e))
