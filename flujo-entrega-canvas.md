# Flujo rápido: plantilla de Drive → Excel resuelto → entrega en Canvas

Para: Claude Code en el PC de Sergio (Windows). Objetivo: que entregar una actividad del campus (Canvas de la Universidad Europea, `campus.europaeducationgroup.es`) sea un comando de segundos, sin pasar archivos "a mano" por el navegador.

## 1. Por qué el flujo actual es lento

| Paso actual | Problema |
|---|---|
| Descargar la plantilla con el conector de Drive en la nube | Bien, pero el archivo queda en un contenedor remoto, no en el PC |
| Rellenar y recalcular en Python | Bien (rápido) |
| Llevar el .xlsx al formulario de Canvas en Chrome | La extensión de Chrome no puede usar el selector de archivos de Windows. Hubo que pasar el Excel en base64 por trozos por JavaScript, verificar hashes y reconstruirlo. ~10 min, frágil |
| Si se borra el adjunto o se recarga la pestaña | Hay que repetirlo |

Clave: **el cuello de botella es mover el archivo hasta Canvas**. Si el trabajo se hace en el propio PC (donde ya están el archivo y el navegador con la sesión iniciada), ese paso desaparece.

## 2. Flujo propuesto (todo local, con Claude Code)

```
[1] Localizar actividad ─► [2] Obtener plantilla ─► [3] Resolver y recalcular
         │                                                   │
         ▼                                                   ▼
  Canvas API (lista de tareas,                     .xlsx en carpeta local
  enunciado, adjuntos)                             + resumen de resultados
                                                             │
                                                             ▼
                                   [4] Revisión del alumno (SIEMPRE, obligatorio)
                                                             │  "ok, entrega"
                                                             ▼
                                   [5] Subir y entregar vía Canvas API
                                                             │
                                                             ▼
                                   [6] Comprobar entrega (estado + archivo)
```

### Paso 1. Localizar la actividad
- `GET /api/v1/courses/{course_id}/assignments?search_term=ACTIVIDAD PRACTICA 4`
- Curso de Gestión Financiera: `course_id = 159478` (Actividad 4 = assignment `1130539`).
- De la respuesta se sacan `description` (HTML con los enlaces a los adjuntos), `due_at`, `submission_types` y `allowed_extensions`.

### Paso 2. Obtener la plantilla
Opción A (recomendada): descargarla directamente de Canvas.
- Los adjuntos del enunciado son `/courses/159478/files/{file_id}`. `GET /api/v1/files/{file_id}` devuelve `url` de descarga.

Opción B: desde Drive. Si Sergio tiene **Google Drive para escritorio**, los archivos ya están en `G:\Mi unidad\...` y basta con leer la ruta. No hace falta API de Google.

### Paso 3. Resolver la plantilla
- `openpyxl` para escribir **fórmulas** (no valores) solo en las celdas de entrada/resultado de la plantilla, respetando su formato.
- Recalcular con LibreOffice headless (`soffice --headless --convert-to xlsx`) o abrir con Excel vía `xlwings`/COM si está instalado, y leer los valores para el resumen.
- Nombre de salida: `actividad_practica_{N}_sergioBlanco.xlsx`.
- La lógica de cada tema (fórmulas de Letras del Tesoro, CAPM/WACC, préstamos…) la escribe Claude en cada caso. Esto no se automatiza al 100% porque cada plantilla es distinta.

### Paso 4. Revisión (puerta obligatoria)
- El script **nunca entrega por defecto**. Muestra un resumen (resultados clave, ruta del archivo) y abre el Excel.
- Solo se pasa al paso 5 con `--entregar` o con una confirmación explícita.

### Paso 5. Subir y entregar (Canvas REST API, 3 llamadas)
1. Pedir hueco de subida:
   `POST /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/self/files`
   con `name`, `size`, `content_type`. Respuesta: `upload_url` + `upload_params`.
2. Subir el archivo: `POST upload_url` (multipart) con todos los `upload_params` **y** el campo `file` al final. Si responde 3xx, hacer `GET` a la `Location` (con token) para confirmar. Se obtiene `id` del archivo.
3. Crear la entrega:
   `POST /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions`
   con `submission[submission_type]=online_upload` y `submission[file_ids][]={id}`.

### Paso 6. Verificar
- `GET /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/self` y comprobar `workflow_state = submitted`, `submitted_at` y el nombre/tamaño del adjunto.

## 3. Qué necesita a nivel técnico

| Requisito | Detalle |
|---|---|
| Claude Code en el PC | Para tener acceso al archivo local y a la red de la universidad sin intermediarios |
| Python 3.11+ | `requests`, `openpyxl`, `python-dotenv` |
| LibreOffice (o Excel) | Para recalcular fórmulas antes de revisar |
| **Token de acceso de Canvas** | Canvas → Cuenta → Configuración → "Tokens de acceso aprobados" → "+ Nuevo token de acceso". Ponle fecha de caducidad. Si la universidad tiene esta opción desactivada, usar el plan B (sección 5) |
| Variables de entorno (`.env`, **fuera de git**) | `CANVAS_BASE_URL=https://campus.europaeducationgroup.es`, `CANVAS_TOKEN=...` |

Seguridad:
- El token da acceso a toda la cuenta de Canvas: no se pega en el chat, no se sube a ningún repo y se guarda solo en `.env` (añadido a `.gitignore`). Revocarlo al acabar el curso.
- El script solo actúa sobre el `course_id` y `assignment_id` indicados.

## 4. Estructura sugerida (skill o CLI)

```
canvas-entregas/
├── .env                  # CANVAS_BASE_URL, CANVAS_TOKEN (no versionar)
├── canvas.py             # cliente mínimo: get, post, paginación por Link header
├── buscar.py             # paso 1: lista tareas pendientes y su enunciado/adjuntos
├── descargar.py          # paso 2: baja plantilla y adjuntos a ./actividades/{N}/
├── entregar.py           # pasos 5-6: sube y entrega (dry-run por defecto)
└── SKILL.md              # instrucciones para Claude: cuándo usarlo y la puerta de revisión
```

Comandos objetivo:
```
python buscar.py --curso 159478                        # ver tareas pendientes
python descargar.py --curso 159478 --tarea 1130539     # bajar plantilla y enunciado
#   (Claude resuelve la plantilla con openpyxl)
python entregar.py --curso 159478 --tarea 1130539 \
    --archivo actividades/4/actividad_practica_4_sergioBlanco.xlsx           # dry-run: muestra qué haría
python entregar.py ... --entregar                       # entrega real tras revisar
```

Criterios de aceptación:
- `entregar.py` sin `--entregar` no hace ninguna llamada `POST`.
- Antes de subir, comprueba que la extensión está en `allowed_extensions` y que la tarea está abierta (`locked_for_user = false`).
- Tras entregar, imprime `submitted_at` y el nombre del archivo que Canvas tiene registrado.
- Errores HTTP con mensaje claro (401 token caducado, 403 sin permiso, 422 tipo de entrega no permitido).

## 5. Plan B si no se puede crear token de Canvas

**Playwright con el perfil de Chrome ya logueado** (local, en el PC):
- Abrir la URL de la tarea, pulsar "Empezar tarea" y usar `page.set_input_files('#submission_file_drop_0', ruta_local)`. Esto sí puede usar archivos locales, al contrario que la extensión.
- Parar antes de "Entregar tarea" y pedir confirmación.
- Inconveniente: depende del HTML de Canvas (si cambian los selectores, hay que ajustarlo).

**Atajo sin código:** el formulario de entrega ya tiene una pestaña **"Google Drive (LTI 1.3)"**. Desde ahí se elige el archivo de Drive y se entrega sin descargar nada. Es manual, pero son unos 3 clics.

## 6. Extras para que Claude trabaje más rápido con Canvas

### 6.1 Convertirlo en un servidor MCP (lo más útil)
En vez de scripts sueltos, envolver el cliente de Canvas como **servidor MCP local**. Así cualquier sesión de Claude (Claude Code o la app de escritorio) tiene herramientas nativas y no tiene que navegar por el HTML.
Herramientas sugeridas (solo lectura salvo las marcadas):

| Herramienta | Endpoint Canvas | Para qué |
|---|---|---|
| `listar_cursos` | `GET /api/v1/courses?enrollment_state=active` | Ids de todas las asignaturas |
| `tareas_pendientes` | `GET /api/v1/users/self/todo` y `GET /api/v1/planner/items?start_date=hoy` | Qué hay que entregar y cuándo, en todas las asignaturas a la vez |
| `ver_tarea` | `GET /api/v1/courses/{c}/assignments/{a}?include[]=submission&include[]=rubric` | Enunciado, rúbrica, estado de mi entrega |
| `listar_modulos` | `GET /api/v1/courses/{c}/modules?include[]=items` | Estructura del curso (temas → archivos) |
| `buscar_archivos` | `GET /api/v1/courses/{c}/files?search_term=` | Encontrar un PDF/PPT por nombre |
| `descargar_archivo` | `GET /api/v1/files/{id}` → `url` | Bajarlo a una carpeta local |
| `leer_pagina` | `GET /api/v1/courses/{c}/pages/{url}` | Páginas de contenido en HTML limpio |
| `anuncios` | `GET /api/v1/announcements?context_codes[]=course_{c}` | Avisos del profesor (cambios de fecha, pistas del examen) |
| `notas_y_feedback` | `GET /api/v1/courses/{c}/students/submissions?student_ids[]=self&include[]=submission_comments&include[]=rubric_assessment` | Notas y comentarios de corrección para repasar errores |
| `calendario` | `GET /api/v1/calendar_events?context_codes[]=course_{c}` | Fechas de exámenes |
| `entregar` ✋ | sección 2, paso 5 | **Requiere confirmación explícita** |
| `publicar_en_foro` ✋ | `POST .../discussion_topics/{t}/entries` | **Requiere confirmación explícita** |

Antes de desarrollarlo, buscar si ya existe un servidor MCP de Canvas de código abierto que cubra esto y adaptarlo (revisar su código antes de darle el token).

### 6.2 Sincronización local del curso
- Comando `sync --curso 159478`: recorre módulos y archivos y los descarga a `Cursos/Gestion_Financiera/{modulo}/` manteniendo nombres.
- **Incremental**: guarda `id` + `updated_at` de cada archivo en un `index.json` y solo baja lo nuevo o modificado.
- **Conversión automática a texto** al descargar, para que Claude lea sin abrir binarios:
  - `.pptx` → `.md` con el texto de cada diapositiva (`python-pptx`), como se hizo con los temas 4–7.
  - `.pdf` → `.md` (`pdfplumber`). Si no tiene texto (PDF escaneado, como el Caso Práctico 2), renderizar páginas a imagen (`pypdfium2`) y marcarlo como "escaneado".
  - `.docx` → `.md` (`python-docx`/`pandoc`). `.xlsx`: listar hojas, celdas de entrada y fórmulas.
- Resultado: una carpeta que se puede subir tal cual a un proyecto de Claude como contexto.

### 6.3 Caché y velocidad
- Paginación siguiendo la cabecera `Link` con `per_page=100` (menos llamadas).
- Caché local de respuestas de solo lectura (TTL 1 h) para no repetir llamadas.
- Respetar `X-Rate-Limit-Remaining`; si baja, esperar.
- Mapa fijo `nombre → course_id` en `.env` o `cursos.json` para no buscar ids cada vez.

### 6.4 Navegador, solo cuando no haya API
- Si algo solo existe en la web (herramientas LTI externas, vídeos de Studio), usar Playwright con el perfil de Chrome ya logueado. No usar la extensión de Chrome para archivos, porque no puede usar el selector de Windows.
- Para leer páginas, priorizar la API de Pages o `get_page_text` antes que capturas de pantalla.

### 6.5 Avisos automáticos (opcional)
- Tarea programada diaria que llame a `tareas_pendientes` + `anuncios` y te mande un resumen: qué vence esta semana, avisos nuevos y notas publicadas.

### 6.6 Límites a respetar
- Nada que se envíe en nombre de Sergio (entregas, foros, mensajes) sin su "sí" explícito.
- No automatizar cuestionarios/exámenes de Canvas (`quizzes`). Quedan fuera del alcance.
- El token, solo en `.env` local. Revocarlo si se comparte el PC o al acabar el curso.

## 7. Reparto de trabajo

| Tarea | Quién |
|---|---|
| Crear token de Canvas y `.env` | Sergio (una vez) |
| Desarrollar `canvas-entregas` y el `SKILL.md` | Claude Code |
| Resolver cada plantilla (fórmulas del tema) | Claude, en cada actividad |
| Revisar el Excel y decir "entrega" | Sergio, siempre |
