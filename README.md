# canvasconnector

**Entrega tus actividades de Canvas en segundos, sin pelearte con el navegador.**

Si tu universidad usa **Canvas** como campus virtual, esta herramienta te deja hacerlo todo
desde tu ordenador: ver lo que tienes pendiente, descargar el enunciado y la plantilla,
preparar tu Excel y entregarlo. Funciona sola con unos comandos, y aún mejor con
[Claude Code](https://claude.com/claude-code): se lo pides en tu idioma y lo hace por ti.

> **Tranquilo: nunca entrega nada sin tu permiso.** Antes de enviar, siempre te enseña el
> resultado y espera a que digas "entrégalo".

---

## ¿Qué puedes hacer con ella?

- **Ver qué tienes pendiente** en todas tus asignaturas a la vez, con fechas.
- **Bajar el enunciado y las plantillas** de una actividad a una carpeta de tu PC.
- **Revisar tu Excel**: lo recalcula y te avisa si alguna fórmula da error (`#DIV/0!`, `#REF!`…).
- **Entregar la actividad** y comprobar que Canvas la ha recibido bien.
- **Consultar el campus** con Claude: anuncios del profesor, notas y comentarios de corrección,
  fechas de examen, buscar un PDF del temario…
- **Limpiar después**: cuando la entrega queda confirmada, borra los archivos de trabajo.

Con Claude Code basta con pedirlo así:

```
¿Qué tengo pendiente esta semana?
Bájame la actividad práctica 6 de Gestión Financiera y ayúdame a resolverla
¿Qué me comentó el profesor en la actividad 4?
¿Hay anuncios nuevos en Fiscalidad?
```

---

## Qué necesitas

| | |
|---|---|
| Un ordenador con **Windows** | En Mac o Linux funciona casi todo, pero está pensado para Windows |
| **Python 3.11 o superior** | Descárgalo gratis de [python.org](https://www.python.org/downloads/). Al instalarlo, marca *"Add Python to PATH"* |
| **Microsoft Excel** o **LibreOffice** | Solo para recalcular fórmulas. Si no tienes ninguno, lo demás funciona igual |
| Tu **token de Canvas** | Una "contraseña" para programas. Abajo te explico cómo sacarlo en 1 minuto |
| *(Opcional)* **Claude Code** | Para pedírselo todo hablando en vez de escribir comandos |

---

## Instalación

### Paso 1. Descarga el proyecto

Pulsa el botón verde **Code → Download ZIP** de esta página y descomprímelo donde quieras
(por ejemplo, en `Documentos\canvasconnector`).

O, si usas git: `git clone https://github.com/SergDeved/canvasconnector.git`

### Paso 2. Saca tu token de Canvas

1. Entra en tu campus de Canvas.
2. Ve a **Cuenta → Configuración**.
3. Baja hasta **Tokens de acceso aprobados** y pulsa **+ Nuevo token de acceso**.
4. Escribe para qué es (por ejemplo, "canvasconnector") y **ponle fecha de caducidad**
   (por ejemplo, el final del curso).
5. Copia el token que aparece. **Solo se muestra una vez.**

> Si no te aparece la opción, tu universidad la tiene desactivada y esta herramienta no
> podrá conectarse.

### Paso 3. Instala la herramienta

**Opción fácil, con Claude Code:** abre la carpeta del proyecto en Claude Code y escribe:

```
Instálame este proyecto siguiendo el README.
```

Cuando termine, sigue en el paso 4 para pegar tu token tú mismo.

**Opción manual:** abre una terminal (PowerShell) dentro de la carpeta del proyecto y ejecuta:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python instalar.py
```

El último comando instala la skill en Claude Code y conecta el servidor MCP. Si no usas
Claude, puedes saltártelo.

### Paso 4. Pega tu token

Abre el archivo **`.env`** (no `.env.example`) con el Bloc de notas y déjalo así:

```
CANVAS_BASE_URL=https://tu-campus.instructure.com
CANVAS_TOKEN=pega_aqui_tu_token
```

En `CANVAS_BASE_URL` pon la dirección de tu campus, la que ves en el navegador al entrar
en Canvas, sin nada detrás del dominio.

> **No pegues el token en `.env.example`**: ese archivo se sube a GitHub. `.env` es privado
> y nunca se sube.

### Paso 5. Comprueba que funciona

```powershell
.venv\Scripts\python buscar.py
```

Si ves la lista de tus asignaturas, ¡ya está! 🎉

---

## Cómo se usa

### Con Claude Code (recomendado)

Habla con Claude con normalidad, o llama a la skill por su nombre para asegurarte de que la usa:

```
/canvas-entregas ¿qué tengo pendiente?
/canvas-entregas descarga y resuelve la actividad práctica 6
```

Claude seguirá siempre el mismo camino:

1. Busca la actividad y descarga el enunciado y la plantilla.
2. La prepara y comprueba que no haya errores.
3. **Te enseña el resultado y te abre el Excel para que lo revises.**
4. Solo cuando le dices *"entrégala"*, la sube y confirma con Canvas que ha llegado bien.

### Sin Claude, con comandos

Abre PowerShell en la carpeta del proyecto. Cambia los números por los de tu curso y tu tarea:
los ves en la dirección de la página de la tarea en Canvas,
`.../courses/`**`159478`**`/assignments/`**`1130539`**.

| Quiero… | Comando |
|---|---|
| Ver mis asignaturas y lo pendiente | `.venv\Scripts\python buscar.py` |
| Ver las tareas de una asignatura | `.venv\Scripts\python buscar.py --curso 159478` |
| Leer el enunciado de una tarea | `.venv\Scripts\python buscar.py --curso 159478 --tarea 1130539` |
| Descargar enunciado y plantillas | `.venv\Scripts\python descargar.py --curso 159478 --tarea 1130539` |
| Revisar mi Excel (recalcular y ver resultados) | `.venv\Scripts\python recalcular.py "ruta\al\archivo.xlsx" --abrir` |
| Comprobar si se puede entregar (no envía nada) | `.venv\Scripts\python entregar.py --curso 159478 --tarea 1130539 --archivo "ruta\al\archivo.xlsx"` |
| **Entregar de verdad** | lo mismo que arriba, añadiendo `--entregar` al final |
| Ver si mi entrega ha llegado | `.venv\Scripts\python entregar.py --curso 159478 --tarea 1130539 --verificar` |

Las descargas van a la carpeta `actividades\`. Cuando una entrega queda confirmada, su carpeta
se borra sola (añade `--conservar` si quieres guardarla).

### Bajar y organizar todo el material de una asignatura

Con Claude, pídelo así:

```
Bájame todo el material de Gestión Financiera de Canvas, organízalo por temas y súbelo a mi Drive
```

Claude te enseña primero un plan con dónde irá cada archivo y cada tarea, para que lo corrijas.
Después lo descarga todo en tu PC (temario, ejercicios, enunciados de tareas y lo que entregaste) y
lo convierte a texto, para que te pueda hacer resúmenes o simulacros de examen con el temario real.
Por último lo sube a Google Drive creando las carpetas que falten.

Las siguientes veces solo baja lo nuevo y **avisa si un profesor ha cambiado un archivo**, aunque
tenga el mismo nombre. La versión anterior se guarda por si acaso.

**¿No usas Google Drive?** No pasa nada: todo se guarda en tu PC, por defecto en
`Documentos\Canvas`. Díselo a Claude ("sin Drive, solo en local") y no te preguntará más por ello.
Si usas **OneDrive o Dropbox**, pide que la carpeta esté dentro de la suya y se sincronizará sola.

Sin Claude: `.venv\Scripts\python sync.py --curso 159478 --alta "GESTION FINANCIERA" --sin-drive`
y después `.venv\Scripts\python sync.py --curso 159478 --todo`. Para elegir otra carpeta, añade
`--espejo "D:\Uni"` al dar de alta. La subida a Drive solo funciona a través de Claude.

---

## Tu seguridad

- **El token es como tu contraseña de Canvas.** No lo compartas, no lo pegues en chats y no lo
  subas a ningún sitio. Solo debe estar en el archivo `.env`.
- **Ponle fecha de caducidad** y bórralo en Canvas (Cuenta → Configuración) cuando acabe el curso
  o si crees que alguien lo ha visto.
- Todo funciona **en tu ordenador**: tus archivos y tu token no pasan por ningún servidor
  de terceros, solo por el de tu universidad.

---

## Uso responsable

Esta herramienta te ahorra el trabajo mecánico: descargar, subir y comprobar. **El aprendizaje
sigue siendo tuyo.** Revisa siempre lo que entregas y consulta las normas de tu universidad sobre
el uso de IA en las actividades.

**No hace cuestionarios ni exámenes de Canvas, ni lo hará.** Responder una evaluación en nombre
de otra persona es fraude académico.

---

## Preguntas frecuentes

**Me sale "Faltan CANVAS_BASE_URL o CANVAS_TOKEN".**
No has creado el archivo `.env` o está vacío. Repite los pasos 3 y 4.

**Me sale "HTTP 401".**
El token ha caducado o está mal copiado. Crea uno nuevo en Canvas y pégalo en `.env`.

**Me sale "HTTP 403".**
No tienes permiso para esa acción, o la tarea está cerrada.

**Me sale "Extensión no permitida".**
La tarea solo acepta ciertos tipos de archivo. El mensaje te dice cuáles.

**No se borra la carpeta después de entregar.**
Seguramente tienes el Excel abierto. Ciérralo y borra la carpeta a mano. La entrega está hecha.

**¿Puedo entregar una tarea dos veces?**
Sí, si la tarea lo permite. Canvas guarda un nuevo intento y la herramienta te avisa antes.

---

## Para desarrolladores

<details>
<summary>Estructura, servidor MCP y pruebas</summary>

| Archivo | Qué hace |
|---|---|
| `canvas.py` | Cliente de la API REST de Canvas: paginación, caché, errores legibles y subida de archivos en 3 pasos |
| `buscar.py`, `descargar.py`, `entregar.py` | Comandos de línea de comandos |
| `recalcular.py` | Recalcula un `.xlsx` con Excel (COM) o LibreOffice y lista fórmulas y valores |
| `mcp_server.py` | Servidor MCP con herramientas de consulta y entrega para Claude |
| `sync.py` | Sincroniza el material del curso: plan editable, descarga, detección de cambios (id, fecha, SHA-256), tareas, conversión a texto y preparación de la subida a Drive |
| `SKILL.md` | Instrucciones de la skill `canvas-entregas` para Claude Code (genérica; `{{PROYECTO}}` se sustituye al instalar) |
| `instalar.py` | Instala la skill y registra el servidor MCP. Añade `skill_local.md` (tus notas personales, ignorado por git) si existe |
| `tests/` | Pruebas contra un Canvas simulado (no necesitan token) |
| [flujo-entrega-canvas.md](flujo-entrega-canvas.md) | Documento de diseño |

**Servidor MCP** (lo registra `instalar.py`): `listar_cursos`, `tareas_pendientes`, `listar_tareas`,
`ver_tarea`, `listar_modulos`, `buscar_archivos`, `descargar_archivo`, `leer_pagina`, `anuncios`,
`notas_y_feedback`, `calendario` y `entregar`, que solo envía con `confirmado=True`.

**Sincronización:** configuración en `sync_config.json` (ver `sync_config.example.json`; se crea
con `--alta`). Índice por curso en `<espejo>/_sync/<curso>.json`. `python sync.py --help` lista
todas las opciones.

**Pruebas:**

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

**Códigos de salida:** 0 correcto · 1 error de Canvas o de configuración · 2 no se puede entregar ·
3 enviada pero sin confirmar · 4 celdas con error en el Excel.

</details>
