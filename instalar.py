"""Instala la skill `canvas-entregas` y registra el servidor MCP `canvas` en Claude Code.

  .venv\\Scripts\\python instalar.py             # skill + MCP
  .venv\\Scripts\\python instalar.py --sin-mcp   # solo la skill

- Copia SKILL.md a ~/.claude/skills/canvas-entregas/ con la ruta de este proyecto.
- Si existe skill_local.md (notas personales: tus cursos, tus reglas de carpetas…; no se sube
  a git), lo añade al final de la skill instalada.
- Registra el servidor MCP en ~/.claude.json (hace antes una copia .bak).
Vuelve a ejecutarlo cada vez que cambies SKILL.md o skill_local.md.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def instalar_skill() -> Path:
    texto = (RAIZ / "SKILL.md").read_text(encoding="utf-8").replace("{{PROYECTO}}", str(RAIZ))
    local = RAIZ / "skill_local.md"
    if local.exists():
        texto = texto.rstrip() + "\n\n## Notas personales del alumno\n\n" + local.read_text(encoding="utf-8").strip() + "\n"
    destino = Path.home() / ".claude" / "skills" / "canvas-entregas" / "SKILL.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")
    return destino


def registrar_mcp() -> Path:
    cfg = Path.home() / ".claude.json"
    datos = json.loads(cfg.read_text(encoding="utf-8")) if cfg.exists() else {}
    if cfg.exists():
        shutil.copyfile(cfg, cfg.with_suffix(".json.bak"))
    python = RAIZ / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    datos.setdefault("mcpServers", {})["canvas"] = {
        "type": "stdio", "command": str(python), "args": [str(RAIZ / "mcp_server.py")], "env": {}}
    texto = json.dumps(datos, indent=2, ensure_ascii=False)
    json.loads(texto)
    cfg.write_text(texto, encoding="utf-8")
    return cfg


def main() -> int:
    ap = argparse.ArgumentParser(description="Instalar skill y servidor MCP en Claude Code")
    ap.add_argument("--sin-mcp", action="store_true")
    a = ap.parse_args()
    print(f"Skill instalada en {instalar_skill()}")
    if not a.sin_mcp:
        print(f"Servidor MCP 'canvas' registrado en {registrar_mcp()} (copia previa: .claude.json.bak)")
    if not (RAIZ / ".env").exists():
        print("\nFalta el archivo .env con tu token de Canvas: copia .env.example a .env y rellénalo.")
    print("\nReinicia Claude Code (o recarga VS Code) para que cargue los cambios.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
