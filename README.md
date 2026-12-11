# canvasconnector

**Tu campus de Canvas, manejado hablando con Claude.**

Pídele a Claude cosas como *"¿qué tengo pendiente esta semana?"*, *"bájame la práctica 6"* o
*"organízame todo el temario de Fiscalidad"*, y lo hace por ti desde tu ordenador: sin pelearte
con el navegador, sin descargar archivos uno a uno.

> 🔒 **Nunca entrega nada sin tu permiso.** Antes de enviar una actividad te enseña el resultado
> y espera a que tú digas "entrégala".

---

## ¿Qué puede hacer?

| Le dices… | Y Claude… |
|---|---|
| *¿Qué tengo pendiente?* | Te lista las entregas de todas tus asignaturas, con fecha |
| *Bájame la actividad 6 de Gestión Financiera* | Descarga el enunciado y la plantilla, te ayuda a resolverla y comprueba que el Excel no tiene errores |
| *Entrégala* | La sube a Canvas y comprueba que ha llegado bien |
| *¿Qué me comentó el profesor en la práctica 4?* | Te enseña tu nota y los comentarios de corrección |
| *¿Hay anuncios nuevos?* / *¿Cuándo es el examen?* | Lee los avisos y el calendario del curso |
| *Organízame todo el material de Fiscalidad* | Descarga temario, ejercicios y tareas, y lo ordena en carpetas por tema |
| *¿Hay algo nuevo en el campus?* | Baja solo lo nuevo y te avisa si un profesor ha cambiado algún archivo |
| *Hazme un simulacro de examen del tema 7* | Usa el temario real de tu profesor para prepararte preguntas |

Tus archivos se guardan en tu ordenador. Si quieres, también en Google Drive.

---

## Qué necesitas

- ✅ Un ordenador con **Windows**.
- ✅ **[Claude Code](https://claude.com/claude-code)** instalado (la app de escritorio vale).
- ✅ Que tu universidad use **Canvas** y te deje crear un *token* (lo vemos en el paso 3).
- ➕ *Opcional:* **Excel**, para que Claude compruebe las fórmulas de tus prácticas.
- ➕ *Opcional:* **Google Drive** conectado en Claude, si quieres copia en la nube.

---

## Instalación (unos 10 minutos)

### 1. Instala Python

Descárgalo gratis de **[python.org/downloads](https://www.python.org/downloads/)** y ejecútalo.

> ⚠️ En la primera pantalla del instalador, **marca la casilla "Add python.exe to PATH"** antes
> de pulsar *Install Now*. Si se te olvida, desinstálalo y vuelve a instalarlo marcándola.

### 2. Descarga este proyecto

1. Arriba en esta página, pulsa el botón verde **`<> Code`** y luego **Download ZIP**.
2. Descomprime el ZIP en tu carpeta **Documentos** (clic derecho → *Extraer todo*).

### 3. Saca tu token de Canvas

El token es como una contraseña que permite a Claude entrar en tu campus.

1. Entra en Canvas desde el navegador.
2. Haz clic en **Cuenta** (tu foto, a la izquierda) → **Configuración**.
3. Baja hasta **Tokens de acceso aprobados** → **+ Nuevo token de acceso**.
4. En *Propósito* escribe `Claude`, y pon como **fecha de caducidad** el final del curso.
5. Pulsa **Generar token** y **cópialo**. ⚠️ Solo se enseña una vez.

> Si no te aparece esa opción, tu universidad la tiene desactivada y esta herramienta no podrá
> conectarse.

### 4. Haz doble clic en `instalar.bat`

Está dentro de la carpeta que descomprimiste. Se abrirá una ventana negra que lo instala todo sola.

> Si Windows muestra un aviso azul ("Windows protegió su PC"), pulsa **Más información →
> Ejecutar de todas formas**.

Al final se abrirá el **Bloc de notas** con dos líneas para rellenar:

```
CANVAS_BASE_URL=https://campus.tuuniversidad.es
CANVAS_TOKEN=pega_aqui_tu_token
```

- En la primera, la dirección de tu campus tal como la ves en el navegador, solo hasta el
  primer `/` (por ejemplo `https://campus.miuniversidad.es`).
- En la segunda, el token que copiaste.

Guarda (**Ctrl + G** o **Ctrl + S**) y cierra el Bloc de notas.

### 5. ¡Pruébalo!

Cierra y vuelve a abrir Claude Code, y escríbele:

```
/canvas-entregas ¿qué tengo pendiente?
```

Si te responde con tus asignaturas y tareas, ya está todo listo. 🎉

> **¿Prefieres que lo haga Claude?** En vez de los pasos 1, 2 y 4, abre la carpeta del proyecto
> en Claude Code y escríbele *"Instálame este proyecto siguiendo el README"*. El token (paso 3)
> pégalo siempre tú en el archivo `.env`.

---

## Cómo se usa

Habla con Claude con normalidad. Si alguna vez no usa la herramienta, empieza tu mensaje con
**`/canvas-entregas`** para que la use seguro.

**Entregar una actividad** siempre sigue estos pasos:

1. Claude descarga el enunciado y la plantilla.
2. La prepara y comprueba que no haya errores.
3. **Te enseña el resultado y te abre el Excel** para que lo revises.
4. Solo cuando tú dices *"entrégala"*, la sube y confirma con Canvas que ha llegado.

Cuando la entrega queda confirmada, borra sus archivos de trabajo para no ocupar espacio
(dile *"entrégala pero guárdame el archivo"* si los quieres conservar).

---

## ¿Dónde se guardan mis archivos?

- **En tu ordenador**, en `Documentos\Canvas`, ordenados por asignatura y tema.
  Puedes pedirle a Claude otra carpeta.
- **¿Usas OneDrive o Dropbox?** Pide que la carpeta esté dentro de la suya y tendrás copia en
  la nube automáticamente.
- **¿Usas Google Drive?** Conecta Google Drive en los ajustes de conectores de Claude y pídele
  *"súbelo a mi Drive"*. Crea las carpetas que falten.
- **¿No quieres nube?** Dile *"solo en local, sin Drive"* y no volverá a preguntarlo.

---

## Seguridad y uso responsable

- 🔑 **El token es como tu contraseña de Canvas.** Solo debe estar en el archivo `.env` (que es
  privado). No lo pegues en chats ni en `.env.example`. Si crees que alguien lo ha visto, bórralo
  en Canvas y crea otro.
- 💻 Todo funciona **en tu ordenador**: tu token y tus archivos solo van a tu universidad (y a tu
  Drive si tú lo pides).
- 🎓 **El aprendizaje sigue siendo tuyo.** Revisa siempre lo que entregas y consulta las normas de
  tu universidad sobre el uso de IA.
- 🚫 **No hace cuestionarios ni exámenes de Canvas**, ni lo hará: sería suplantarte en una
  evaluación. Sí te ayuda a prepararlos.

---

## Si algo falla

| Mensaje | Qué hacer |
|---|---|
| *No encuentro Python* | Haz el paso 1 marcando "Add python.exe to PATH" y vuelve a ejecutar `instalar.bat` |
| *Faltan CANVAS_BASE_URL o CANVAS_TOKEN* | Abre el archivo `.env` con el Bloc de notas y rellena las dos líneas |
| *HTTP 401* | El token ha caducado o está mal copiado: crea uno nuevo (paso 3) y pégalo en `.env` |
| *HTTP 403* | No tienes permiso, o la tarea ya está cerrada |
| *Extensión no permitida* | La tarea solo admite ciertos archivos; el mensaje te dice cuáles |
| Claude no conoce la herramienta | Cierra y abre Claude Code. Si sigue igual, vuelve a ejecutar `instalar.bat` |
| Cualquier otra cosa | Cópiale el mensaje de error a Claude y pídele ayuda |

---

<details>
<summary><b>Para desarrolladores</b></summary>

### Instalación manual

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # y rellénalo
.venv\Scripts\python instalar.py   # skill en ~/.claude/skills + servidor MCP en ~/.claude.json
```

`instalar.bat` hace lo mismo. En Mac o Linux, la instalación manual funciona igual (con
`.venv/bin/python`); recalcular con Excel y leer `.doc` requieren Windows.

### Comandos

| Comando | Qué hace |
|---|---|
| `buscar.py [--curso C] [--tarea T] [--texto X]` | Cursos, pendientes, tareas y enunciados |
| `descargar.py --curso C --tarea T` | Enunciado y adjuntos a `actividades/` |
| `recalcular.py archivo.xlsx [--celdas ...] [--abrir]` | Recalcula con Excel/LibreOffice y lista fórmulas y valores |
| `entregar.py --curso C --tarea T --archivo X [--entregar] [--conservar]` | Ensayo por defecto; entrega y verifica con `--entregar` |
| `sync.py --curso C [--alta NOMBRE] [--plan] [--todo] [--sin-drive] …` | Sincroniza el material del curso (ver `sync.py --help`) |

Códigos de salida: 0 correcto · 1 error de Canvas/configuración · 2 no se puede entregar ·
3 enviada sin confirmar · 4 celdas con error en el Excel.

### Archivos

| Archivo | Qué es |
|---|---|
| `canvas.py` | Cliente de la API REST de Canvas (paginación, caché, errores legibles, subida en 3 pasos) |
| `mcp_server.py` | Servidor MCP: `listar_cursos`, `tareas_pendientes`, `ver_tarea`, `listar_modulos`, `buscar_archivos`, `descargar_archivo`, `leer_pagina`, `anuncios`, `notas_y_feedback`, `calendario`, `entregar` (solo con `confirmado=True`) |
| `sync.py` | Sincronización: plan editable, detección de cambios (id, fecha, SHA-256), tareas, texto por tema, preparación de subida a Drive |
| `SKILL.md` | Skill `canvas-entregas` (genérica; `{{PROYECTO}}` se sustituye al instalar) |
| `instalar.py` / `instalar.bat` | Instalan la skill (más `skill_local.md` personal si existe, ignorado por git) y registran el MCP |
| `sync_config.json` | Configuración personal de sincronización (ignorada por git; ver `sync_config.example.json`) |
| `tests/` | Pruebas contra un Canvas simulado: `.venv\Scripts\python -m unittest discover -s tests` |
| [flujo-entrega-canvas.md](flujo-entrega-canvas.md) | Documento de diseño original |

</details>
