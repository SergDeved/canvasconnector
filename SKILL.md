---
name: canvas-entregas
description: Trabaja con el campus Canvas del alumno desde el PC - ver tareas pendientes, descargar enunciados y plantillas, resolver y entregar actividades (con revisión obligatoria), sincronizar todo el material del curso, convertirlo a texto para estudiar y subirlo a Google Drive. Úsala cuando pidan algo de Canvas, del campus, de una actividad o práctica, de entregar, de bajar o subir el temario, o de organizar los archivos de una asignatura.
---

# Canvas: entregas y material del curso

Proyecto: `{{PROYECTO}}`. Python: `{{PROYECTO}}\.venv\Scripts\python.exe` (abreviado `py`; ejecuta los scripts desde la carpeta del proyecto).
Credenciales en `{{PROYECTO}}\.env` (`CANVAS_BASE_URL`, `CANVAS_TOKEN`). Nunca muestres, copies ni subas el token. Si falta, explica cómo crearlo (README, paso 2) y que lo pegue en `.env`, nunca en `.env.example`.

Si el servidor MCP `canvas` está conectado, úsalo para consultar (más rápido). Si no, usa los scripts.

## A. Entregar una actividad

1. **Localizar**: `py buscar.py` (cursos y pendientes) · `py buscar.py --curso C --texto "practica 4"` · `py buscar.py --curso C --tarea T` (enunciado, rúbrica, extensiones, estado).
2. **Descargar**: `py descargar.py --curso C --tarea T` → `actividades/<tarea>/enunciado.md` + adjuntos. Abre la plantilla con openpyxl para ver hojas, celdas de entrada (con relleno de color) y huecos de resultado.
3. **Resolver**: copia la plantilla a `actividades/<tarea>/actividad_practica_{N}_<nombre del alumno>.xlsx`. Escribe **fórmulas** (no valores) solo donde pide el enunciado; datos en las celdas de entrada; respeta formato y textos. `py recalcular.py <archivo>` recalcula con Excel y lista fórmula → valor (código 4 = celdas con error: corrígelas). Comprueba los resultados con un cálculo independiente.
4. **Revisión obligatoria**: resume los resultados y la ruta; `py recalcular.py <archivo> --sin-recalcular --abrir`. **No entregues** hasta que el alumno diga explícitamente que se entregue.
5. **Ensayo** (no envía nada): `py entregar.py --curso C --tarea T --archivo <ruta>`.
6. **Entregar** (solo tras el "sí"): mismo comando con `--entregar`. Informa de estado, fecha y archivo registrado. Código 3 = Canvas no la confirma. Si queda verificada se borra `actividades/<tarea>/` (salvo `--conservar`; si el Excel está abierto el borrado falla: que lo cierre).

## B. Sincronizar el material del curso

Configuración en `sync_config.json` (carpeta local raíz `espejo` y cursos). Índice por curso en `<espejo>/_sync/<curso>.json`.

- **Alta de una asignatura**: `py sync.py --curso C --alta "NOMBRE CARPETA" [--drive-id ID_CARPETA_DRIVE]`. Pregunta antes si usa Google Drive: si no, añade `--sin-drive` (todo queda en local y se salta la sección C). Para guardar en otra carpeta, `--espejo "<ruta>"`; si usa OneDrive o Dropbox, una ruta dentro de esa carpeta hace que se sincronice sola. Si ya tiene carpetas en Drive con ids en un mapa `.md` (tablas `| \`ruta\` | \`id\` |` dentro de `<details><summary><b>NOMBRE</b>`), impórtalos con `--importar-mapa <md>`.
- **Informe** (no baja nada): `py sync.py --curso C` → archivos nuevos, actualizados (mismo id con otro tamaño/fecha, o id nuevo con el mismo nombre = el profesor lo reemplazó) y retirados.
- **Desde cero o con muchos cambios**: `py sync.py --curso C --plan` → `<espejo>/_sync/<curso>_plan.json` con el destino propuesto de cada archivo y tarea. **Revísalo y corrígelo** según cómo organiza el alumno sus carpetas (pregúntale si no lo sabes): `Tn/Temario|Ejercicios|Anexos`, `Tn/Tareas/<tarea>`; `"-"` = no descargar. Luego `py sync.py --curso C --todo`.
- **Mantenimiento**: `py sync.py --curso C --todo` → baja lo nuevo, actualiza lo cambiado (versión anterior en `_sync/versiones/`; si el SHA-256 coincide solo cambiaron metadatos), baja tareas nuevas (`Enunciado.html`, adjuntos y `Mi entrega/` con lo que entregó el alumno) y regenera `_Texto/<tema>.md`.
- Tareas de una copia local previa: la primera vez se registran sin duplicar carpetas; las que no encuentre salen con `?`.
- No se descargan cuestionarios ni exámenes de tipo quiz.

## C. Subir a Google Drive (opcional, conector de Google Drive)

Solo si el curso usa Drive (no tiene `"usar_drive": false` en `sync_config.json`) y el conector de Google Drive está disponible. Si no lo está, dile al alumno que puede conectarlo desde los ajustes de conectores de claude.ai o quedarse solo en local.

1. `py sync.py --curso C --preparar-subida` → JSON con `carpetas_a_crear`, `raiz_drive_id` y `archivos` (cada uno con `carpeta_drive_id`, `referencia`, `drive_id_anterior`, `demasiado_grande`).
2. Si `raiz_drive_id` es null: busca o crea la carpeta de la asignatura en Drive y `py sync.py --curso C --registrar-carpeta "" --drive-id ID`.
3. Por cada carpeta de `carpetas_a_crear` (en orden): busca en Drive `parentId = '<id del padre>' and title = '<nombre>'`; si no existe, `create_file` con `contentMimeType: application/vnd.google-apps.folder`. Registra cada una: `--registrar-carpeta "<ruta>" --drive-id ID`.
4. Por cada archivo: `create_file` con `title`, `parentId`, `contentMimeType` = `mime`, `base64Content` = `referencia` y `disableConversionToGoogleType: true`. Si tenía `drive_id_anterior`, manda el antiguo a la papelera con `trash_file`. Después `py sync.py --curso C --marcar-subido "<ruta>" --drive-id <id nuevo>`.
5. `demasiado_grande` (> 7,5 MB): no lo subas; avisa al alumno para que lo suba a mano.
6. Al terminar, borra la carpeta `.subida` del proyecto. Para muchos archivos, avisa antes de cuántas subidas son.

## D. Estudiar

Lee `<espejo>/<asignatura>/_Texto/Tn.md` (o los de Drive) en vez de los binarios. Los PDF escaneados aparecen marcados: si hacen falta, renderízalos a imagen y léelos. Sirve para resúmenes, simulacros de examen con el temario real, o buscar en qué tema se explica algo.

## Límites

- Nada en nombre del alumno (entregas, foros, mensajes) sin su "sí" explícito.
- No resolver ni automatizar cuestionarios o exámenes de Canvas: es fraude académico. Sí ayudar a prepararlos.
- Si una tarea ya está entregada, avisa de que se creará un nuevo intento.
- Errores: 401 = token caducado; 403 = sin permiso o tarea bloqueada; 422 = tipo de entrega no permitido.
