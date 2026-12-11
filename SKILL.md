---
name: canvas-entregas
description: Busca, descarga, resuelve y entrega actividades del campus Canvas de la Universidad Europea (campus.europaeducationgroup.es) desde el PC. Úsala cuando Sergio pida ver tareas pendientes, bajar el enunciado o la plantilla de una actividad, rellenar un Excel de una práctica o entregarla en Canvas.
---

# Entregas en Canvas

Proyecto: `E:\canvasconnector`. Python: `E:\canvasconnector\.venv\Scripts\python.exe` (abreviado `py` abajo).
Credenciales en `E:\canvasconnector\.env` (`CANVAS_BASE_URL`, `CANVAS_TOKEN`). Nunca muestres, copies ni subas el token.

Si el servidor MCP `canvas` está conectado, usa sus herramientas para consultar (más rápido). Si no, usa los scripts.

## Flujo

1. **Localizar la actividad**
   - `py buscar.py` → cursos activos y todo lo pendiente.
   - `py buscar.py --curso 159478 --texto "practica 4"` → id de la tarea.
   - `py buscar.py --curso 159478 --tarea 1130539` → enunciado, rúbrica, extensiones, estado.
2. **Descargar enunciado y plantilla**
   - `py descargar.py --curso 159478 --tarea 1130539` → `actividades/<tarea>/enunciado.md` + adjuntos.
   - Lee `enunciado.md` y abre la plantilla con openpyxl para ver hojas, celdas de entrada y huecos de resultado.
3. **Resolver la plantilla**
   - Copia la plantilla a `actividades/<tarea>/actividad_practica_{N}_sergioBlanco.xlsx`.
   - Escribe **fórmulas** (no valores) solo en las celdas que pide el enunciado. Respeta formato, hojas y textos de la plantilla.
   - `py recalcular.py <archivo.xlsx>` → recalcula con Excel y lista cada fórmula con su valor. Código 4 = hay celdas con error (#DIV/0!, #REF!...): corrígelas.
   - Comprueba los resultados con un cálculo independiente en Python cuando sea posible.
4. **Revisión obligatoria (puerta)**
   - Resume a Sergio los resultados clave y la ruta del archivo; `py recalcular.py <archivo> --sin-recalcular --abrir` lo abre en Excel.
   - **No entregues** hasta que Sergio diga explícitamente que se entregue. Un "ok" a otra cosa no vale.
5. **Ensayo de entrega** (no envía nada)
   - `py entregar.py --curso C --tarea T --archivo <ruta>` → comprueba extensión, tipo de entrega y bloqueo.
6. **Entregar y verificar** (solo tras el "sí")
   - `py entregar.py --curso C --tarea T --archivo <ruta> --entregar`
   - Informa de `estado`, fecha de entrega y nombre/tamaño del archivo que Canvas registra. Código 3 = Canvas no la confirma: díselo y que la revise en el campus.
   - Si la entrega queda verificada, se borra sola la carpeta `actividades/<tarea>/` (Sergio ya tiene los archivos en Drive). Si falla la verificación, no se borra nada. Usa `--conservar` solo si Sergio pide guardarla. Si el Excel sigue abierto, el borrado falla: pide que lo cierre y bórrala después.
   - `py entregar.py --curso C --tarea T --verificar` consulta el estado en cualquier momento.

## Límites

- Nada en nombre de Sergio (entregas, foros, mensajes) sin su "sí" explícito.
- No automatizar cuestionarios ni exámenes (quizzes).
- Si la tarea ya está entregada, avisa de que se creará un nuevo intento antes de entregar.
- Errores: 401 = token caducado (que cree otro); 403 = sin permiso o tarea bloqueada; 422 = tipo de entrega no permitido.

## Ids conocidos

| Curso | course_id |
|---|---|
| Gestión Financiera | 159478 (Actividad 4 = 1130539, Actividad 5 = 1130542) |
| Estadística & Big Data II | 161079 |
| Fiscalidad | 161904 |
| Contabilidad de Costes | 161290 |
| Creatividad e Innovación | 162479 |
| Dirección en Técnicas de Ventas | 160817 |
| Dirección Estratégica II | 161247 |
| Gestión de Recursos Humanos | 161354 |
| Liderazgo Emprendedor | 161761 |
| Marketing Digital | 159863 |
| Planificación y Decisión Empresarial | 172963 |
| Producción y Operaciones | 161519 |
| Simulación Comercial | 162614 |

Si un curso no está aquí: `py buscar.py` (o la herramienta MCP `listar_cursos`).
