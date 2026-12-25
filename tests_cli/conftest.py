"""Testes da CLI: sem SEFAZ, sem e-Nota, sem cofre e sem o perfil real.

Rodar com o Python da biblioteca, que tem pytest:
    ..\\nfe_automatico\\.venv\\Scripts\\python.exe -m pytest tests_cli
"""

import os
import sys
import tempfile
from pathlib import Path

# Antes de importar o app: os caminhos dele saem destas variáveis
_ROOT = tempfile.mkdtemp(prefix="autonfe_teste_")
os.environ["APPDATA"] = os.path.join(_ROOT, "Roaming")
os.environ["LOCALAPPDATA"] = os.path.join(_ROOT, "Local")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.dont_write_bytecode = True
