# canvasconnector

Herramientas para trabajar con un campus **Canvas LMS** desde el PC usando su API REST:
localizar tareas, descargar enunciados y plantillas, recalcular el Excel resuelto y
entregarlo con una revisión obligatoria antes de enviar nada. Incluye un servidor **MCP**
para que Claude (Claude Code o la app de escritorio) consulte el campus con herramientas nativas.

El diseño completo está en [flujo-entrega-canvas.md](flujo-entrega-canvas.md).

## Instalación (Windows)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # y rellena CANVAS_TOKEN
```

**Token:** Canvas → Cuenta → Configuración → *Tokens de acceso aprobados* → *+ Nuevo token de acceso*.
Ponle fecha de caducidad. Da acceso a toda tu cuenta: guárdalo solo en `.env` (ignorado por git)
y revócalo al acabar el curso.

Para recalcular fórmulas hace falta Microsoft Excel o LibreOffice.

## Uso

```powershell
$py = ".venv\Scripts\python"
& $py buscar.py                                        # cursos activos y todo lo pendiente
& $py buscar.py --curso 159478                         # tareas sin entregar del curso
& $py buscar.py --curso 159478 --tarea 1130539         # enunciado, rúbrica y estado
& $py descargar.py --curso 159478 --tarea 1130539      # enunciado.md + adjuntos en actividades/
& $py recalcular.py actividades\...\archivo.xlsx       # recalcula con Excel y muestra resultados
& $py entregar.py --curso 159478 --tarea 1130539 --archivo actividades\...\archivo.xlsx            # ensayo
& $py entregar.py --curso 159478 --tarea 1130539 --archivo actividades\...\archivo.xlsx --entregar # entrega real
& $py entregar.py --curso 159478 --tarea 1130539 --verificar                                      # estado
```

`entregar.py` sin `--entregar` no hace ninguna petición POST. Antes de subir comprueba que la
tarea admite archivos, que la extensión está permitida y que no está bloqueada; después verifica
estado, fecha y nombre/tamaño del archivo registrado. Si la entrega queda verificada, borra la
carpeta de trabajo `actividades/<tarea>/` (nunca nada fuera de `actividades/`); con `--conservar`
la mantiene.

| Código de salida | Significado |
|---|---|
| 0 | correcto |
| 1 | error de Canvas o de configuración (401 token caducado, 403 sin permiso, 422 no permitido…) |
| 2 | la entrega no es posible (extensión, tarea cerrada, tipo de entrega) |
| 3 | se envió pero Canvas no confirma la entrega: revisar en el campus |
| 4 | (`recalcular.py`) hay celdas con error de fórmula |

## Servidor MCP

```powershell
claude mcp add canvas -- E:\canvasconnector\.venv\Scripts\python.exe E:\canvasconnector\mcp_server.py
```

Herramientas: `listar_cursos`, `tareas_pendientes`, `listar_tareas`, `ver_tarea`, `listar_modulos`,
`buscar_archivos`, `descargar_archivo`, `leer_pagina`, `anuncios`, `notas_y_feedback`, `calendario`
(solo lectura) y `entregar`, que sin `confirmado=True` solo devuelve el plan.

## Skill para Claude Code

[SKILL.md](SKILL.md) describe el flujo y la puerta de revisión. Para instalarla, cópiala a
`%USERPROFILE%\.claude\skills\canvas-entregas\SKILL.md`.

## Pruebas

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

Usan un Canvas simulado: no necesitan token ni conexión.

## Límites

- Nada se envía en nombre del alumno sin su confirmación explícita.
- No automatiza cuestionarios ni exámenes.
