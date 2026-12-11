"""Pruebas contra un Canvas simulado (no necesitan token ni red).

  .venv\\Scripts\\python -m unittest discover -s tests -v
"""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import canvas  # noqa: E402

CURSO, TAREA, FILE_ID = 159478, 1130539, 99


class FakeCanvas(BaseHTTPRequestHandler):
    """Simula los endpoints que usa el proyecto y registra cada petición."""
    registro: list = []
    estado: dict = {}

    def log_message(self, *a):
        pass

    def _json(self, codigo, datos, cabeceras=None):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        for k, v in (cabeceras or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _base(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def _leer_cuerpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        self.registro.append(("GET", u.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") != "Bearer TOKEN" and u.path.startswith("/api/"):
            return self._json(401, {"errors": [{"message": "Invalid access token."}]})
        if u.path == "/api/v1/courses":
            pagina = int(q.get("page", ["1"])[0])
            if pagina == 1:
                return self._json(200, [{"id": 1, "name": "Curso A"}],
                                  {"Link": f'<{self._base()}/api/v1/courses?page=2&per_page=100>; rel="next"'})
            return self._json(200, [{"id": 2, "name": "Curso B"}])
        if u.path == f"/api/v1/courses/{CURSO}/assignments/{TAREA}":
            return self._json(200, {
                "id": TAREA, "course_id": CURSO, "name": "ACTIVIDAD PRACTICA 4",
                "due_at": "2026-12-20T22:59:00Z", "locked_for_user": self.estado.get("bloqueada", False),
                "submission_types": ["online_upload"], "allowed_extensions": ["xlsx"],
                "description": f'<p>Usa la <a href="/courses/{CURSO}/files/555/download">plantilla</a>.</p>',
                "submission": {"workflow_state": "unsubmitted"},
                "html_url": f"{self._base()}/courses/{CURSO}/assignments/{TAREA}",
            })
        if u.path == f"/api/v1/files/{FILE_ID}/confirmado":
            return self._json(200, {"id": FILE_ID, "display_name": self.estado["subido_nombre"],
                                    "size": self.estado["subido_tamano"]})
        if u.path == f"/api/v1/courses/{CURSO}/assignments/{TAREA}/submissions/self":
            if self.estado.get("entregado"):
                return self._json(200, {"workflow_state": "submitted", "submitted_at": "2026-12-11T10:00:00Z",
                                        "attempt": 1, "attachments": [
                                            {"id": FILE_ID, "display_name": self.estado["subido_nombre"],
                                             "size": self.estado["subido_tamano"]}]})
            return self._json(200, {"workflow_state": "unsubmitted", "submitted_at": None, "attachments": []})
        if u.path == "/api/v1/files/555":
            return self._json(200, {"id": 555, "display_name": "plantilla.xlsx",
                                    "url": f"{self._base()}/descarga/555"})
        if u.path == "/descarga/555":
            self.send_response(200)
            self.send_header("Content-Length", "4")
            self.end_headers()
            self.wfile.write(b"XLSX")
            return
        self._json(404, {"errors": [{"message": "not found"}]})

    def do_POST(self):
        u = urlparse(self.path)
        cuerpo = self._leer_cuerpo()
        self.registro.append(("POST", u.path, self.headers.get("Authorization")))
        if u.path == f"/api/v1/courses/{CURSO}/assignments/{TAREA}/submissions/self/files":
            datos = parse_qs(cuerpo.decode())
            self.estado["subido_nombre"] = datos["name"][0]
            self.estado["subido_tamano"] = int(datos["size"][0])
            return self._json(200, {"upload_url": f"{self._base()}/subida",
                                    "upload_params": {"key": "abc", "firma": "xyz"}})
        if u.path == "/subida":
            texto = cuerpo.decode("latin-1")
            # Los parámetros van antes que el archivo y el archivo va al final.
            assert texto.index('name="firma"') < texto.index('name="file"'), "orden multipart"
            self.estado["multipart_ok"] = True
            self.send_response(302)
            self.send_header("Location", f"{self._base()}/api/v1/files/{FILE_ID}/confirmado")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if u.path == f"/api/v1/courses/{CURSO}/assignments/{TAREA}/submissions":
            datos = parse_qs(cuerpo.decode())
            assert datos["submission[submission_type]"] == ["online_upload"]
            assert datos["submission[file_ids][]"] == [str(FILE_ID)]
            self.estado["entregado"] = True
            return self._json(201, {"id": 1})
        self._json(404, {})


class PruebasCanvas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeCanvas)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FakeCanvas.registro.clear()
        FakeCanvas.estado.clear()
        self.cv = canvas.Canvas(self.base, "TOKEN")
        self.tmp = tempfile.TemporaryDirectory()
        self.xlsx = Path(self.tmp.name) / "actividad_practica_4_sergioBlanco.xlsx"
        self.xlsx.write_bytes(b"contenido de prueba")

    def tearDown(self):
        self.tmp.cleanup()

    def posts(self):
        return [r for r in FakeCanvas.registro if r[0] == "POST"]

    def test_paginacion_por_link(self):
        cursos = self.cv.get_all("courses")
        self.assertEqual([c["id"] for c in cursos], [1, 2])

    def test_error_401_legible(self):
        malo = canvas.Canvas(self.base, "OTRO")
        with self.assertRaises(canvas.CanvasError) as ctx:
            malo.get("courses")
        self.assertIn("401", str(ctx.exception))
        self.assertIn("caducado", str(ctx.exception))

    def test_ver_tarea(self):
        t = canvas.ver_tarea(self.cv, CURSO, TAREA)
        self.assertEqual(t["archivos_enunciado"], [555])
        self.assertIn("plantilla", t["enunciado"])
        self.assertEqual(t["extensiones_permitidas"], ["xlsx"])

    def test_plan_no_hace_post(self):
        plan = canvas.plan_entrega(self.cv, CURSO, TAREA, self.xlsx)
        self.assertTrue(plan["se_puede_entregar"], plan["problemas"])
        self.assertEqual(self.posts(), [])

    def test_plan_rechaza_extension(self):
        pdf = Path(self.tmp.name) / "x.pdf"
        pdf.write_bytes(b"x")
        plan = canvas.plan_entrega(self.cv, CURSO, TAREA, pdf)
        self.assertFalse(plan["se_puede_entregar"])
        self.assertIn("Extensión .pdf no permitida", plan["problemas"][0])

    def test_plan_rechaza_tarea_bloqueada(self):
        FakeCanvas.estado["bloqueada"] = True
        plan = canvas.plan_entrega(self.cv, CURSO, TAREA, self.xlsx)
        self.assertFalse(plan["se_puede_entregar"])
        with self.assertRaises(canvas.CanvasError):
            canvas.entregar(self.cv, CURSO, TAREA, self.xlsx)
        self.assertEqual(self.posts(), [])

    def test_entrega_completa_y_verificada(self):
        v = canvas.entregar(self.cv, CURSO, TAREA, self.xlsx)
        self.assertTrue(v["correcta"], v)
        self.assertEqual(v["estado"], "submitted")
        self.assertEqual(v["adjuntos"][0]["nombre"], self.xlsx.name)
        self.assertTrue(FakeCanvas.estado.get("multipart_ok"))
        rutas = [r[1] for r in self.posts()]
        self.assertEqual(rutas, [f"/api/v1/courses/{CURSO}/assignments/{TAREA}/submissions/self/files",
                                 "/subida",
                                 f"/api/v1/courses/{CURSO}/assignments/{TAREA}/submissions"])
        # El token no se envía al servidor de subida.
        subida = next(r for r in self.posts() if r[1] == "/subida")
        self.assertIsNone(subida[2])

    def test_descargar_archivo(self):
        ruta = self.cv.descargar_archivo(555, self.tmp.name)
        self.assertEqual(ruta.read_bytes(), b"XLSX")
        self.assertEqual(ruta.name, "plantilla.xlsx")

    def test_cli_entregar_sin_flag_es_ensayo(self):
        r = subprocess.run(
            [sys.executable, str(RAIZ / "entregar.py"), "--curso", str(CURSO), "--tarea", str(TAREA),
             "--archivo", str(self.xlsx)],
            capture_output=True, text=True, encoding="utf-8",
            env={"CANVAS_BASE_URL": self.base, "CANVAS_TOKEN": "TOKEN", "SYSTEMROOT": "C:\\Windows"},
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ENSAYO", r.stdout)
        self.assertEqual(self.posts(), [])

    def test_borrado_solo_dentro_de_actividades(self):
        raiz_original = canvas.RAIZ
        canvas.RAIZ = Path(self.tmp.name)
        try:
            act = Path(self.tmp.name) / "actividades" / "actividad-x"
            act.mkdir(parents=True)
            archivo = act / "entrega.xlsx"
            archivo.write_bytes(b"x")
            otra = Path(self.tmp.name) / "actividades" / "actividad-y"
            otra.mkdir()
            # Fuera de actividades/ o directamente en su raíz: no se borra nada.
            self.assertIsNone(canvas.carpeta_actividad(self.xlsx))
            suelto = Path(self.tmp.name) / "actividades" / "suelto.xlsx"
            suelto.write_bytes(b"x")
            self.assertIsNone(canvas.carpeta_actividad(suelto))
            self.assertIn("no se borra", canvas.borrar_carpeta_actividad(self.xlsx))
            self.assertTrue(self.xlsx.exists())
            # Dentro: borra solo la carpeta de esa actividad.
            canvas.borrar_carpeta_actividad(archivo)
            self.assertFalse(act.exists())
            self.assertTrue(otra.exists())
            self.assertTrue(suelto.exists())
        finally:
            canvas.RAIZ = raiz_original

    def test_html_a_texto(self):
        t = canvas.html_a_texto("<h2>Hola</h2><ul><li>uno</li><li>dos&nbsp;tres</li></ul>")
        self.assertIn("- uno", t)
        self.assertIn("dos tres", t)


class PruebasSync(unittest.TestCase):
    def setUp(self):
        import sync
        self.sync = sync
        self.indice = {"archivos": {
            "1": {"nombre": "Tema 1.pdf", "tamano": 100, "modified_at": "2026-01-01T00:00:00Z", "rutas": ["T1/Temario/Tema 1.pdf"]},
            "2": {"nombre": "Tema 2.pdf", "tamano": 200, "modified_at": "2026-01-01T00:00:00Z", "rutas": ["T2/Temario/Tema 2.pdf"]},
            "3": {"nombre": "Viejo.pdf", "tamano": 50, "modified_at": "2026-01-01T00:00:00Z", "rutas": ["T3/Anexos/Viejo.pdf"]},
            "4": {"nombre": "Tema 4.pdf", "tamano": 400, "modified_at": "2026-01-01T00:00:00Z", "rutas": ["T4/Temario/Tema 4.pdf"]},
        }}

    def test_detecta_nuevo_actualizado_reemplazado_y_retirado(self):
        canvas_hoy = [
            {"id": 1, "display_name": "Tema 1.pdf", "size": 100, "modified_at": "2026-01-01T00:00:00Z"},  # igual
            {"id": 2, "display_name": "Tema 2.pdf", "size": 210, "modified_at": "2026-03-01T00:00:00Z"},  # mismo id, cambia
            {"id": 9, "display_name": "Tema 4.pdf", "size": 400, "modified_at": "2026-03-01T00:00:00Z"},  # reemplazo
            {"id": 7, "display_name": "Nuevo.pdf", "size": 10, "modified_at": "2026-03-01T00:00:00Z"},    # nuevo
        ]
        r = self.sync.comparar(canvas_hoy, self.indice)
        self.assertEqual([f["id"] for f in r["sin_cambios"]], [1])
        self.assertEqual([f["id"] for f in r["nuevos"]], [7])
        actualizados = {f["id"]: viejo for f, viejo, _ in r["actualizados"]}
        self.assertEqual(actualizados, {2: "2", 9: "4"})
        self.assertEqual([x["nombre"] for x in r["retirados"]], ["Viejo.pdf"])

    def test_clave_nombre_ignora_copias_y_espacios(self):
        self.assertEqual(self.sync.clave_nombre("Tema  5 Caso (1).pdf"), self.sync.clave_nombre("tema 5 caso.pdf"))

    def test_tema_y_carpeta_de_tarea(self):
        self.assertEqual(self.sync.tema_de("Módulo 3. Tema 7: coste de capital"), "T7")
        self.assertIsNone(self.sync.tema_de("Bienvenida"))
        self.assertEqual(self.sync.carpeta_tarea("Entrega final", "Tema 2"), "T2/Tareas/Entrega final")
        self.assertEqual(self.sync.carpeta_tarea("EXAMEN 28/10", ""), "Tareas/EXAMEN 28_10")

    def test_carpetas_sin_id_incluye_padres_en_orden(self):
        indice = {"drive_carpetas": {"": "raiz", "T1": "id1"}}
        entradas = [{"carpeta": "T1/Tareas/Actividad 1"}, {"carpeta": "T2/Temario"}, {"carpeta": ""}]
        self.assertEqual(self.sync.carpetas_sin_id(indice, entradas),
                         ["T2", "T1/Tareas", "T2/Temario", "T1/Tareas/Actividad 1"])

    def test_importar_mapa(self):
        md = Path(tempfile.mkdtemp()) / "mapa.md"
        md.write_text("<details><summary><b>OTRA</b></summary>\n| `T1/Temario` | `x` |\n</details>\n"
                      "<details><summary><b>MI CURSO</b></summary>\n| Carpeta | ID |\n|---|---|\n"
                      "| `T1/Temario` | `abc\\_1` |\n| `T2/Tareas/Act 2` | `def` |\n</details>", encoding="utf-8")
        indice = {"drive_carpetas": {}}
        self.assertEqual(self.sync.importar_mapa(md, "MI CURSO", indice), 2)
        self.assertEqual(indice["drive_carpetas"], {"T1/Temario": "abc_1", "T2/Tareas/Act 2": "def"})

    def test_carpeta_propuesta(self):
        self.assertEqual(self.sync.carpeta_propuesta("Tema 8 Valoración.pptx", "Tema 8. Valoración"), "T8/Temario")
        self.assertEqual(self.sync.carpeta_propuesta("Ejercicios tema 8.docx", "Tema 8"), "T8/Ejercicios")
        self.assertEqual(self.sync.carpeta_propuesta("Lectura.pdf", "Bienvenida"), "_Sin clasificar")


class PruebasMCP(unittest.TestCase):
    def test_servidor_registra_herramientas(self):
        import asyncio

        import mcp_server
        herramientas = asyncio.run(mcp_server.app.list_tools())
        nombres = {h.name for h in herramientas}
        for esperado in ("listar_cursos", "tareas_pendientes", "ver_tarea", "listar_modulos",
                         "buscar_archivos", "descargar_archivo", "leer_pagina", "anuncios",
                         "notas_y_feedback", "calendario", "entregar"):
            self.assertIn(esperado, nombres)


if __name__ == "__main__":
    unittest.main()
