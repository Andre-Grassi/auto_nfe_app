import sys

# Força encoding UTF-8 no console do Windows para suportar caracteres Unicode
# Necessário para apps bundled (Flet build) onde o console não usa UTF-8 por padrão
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Compatibilidade com Python 3.12+ (distutils foi removido do stdlib)
# Precisa vir ANTES de qualquer import que use undetected_chromedriver
import types

try:
    from distutils.version import LooseVersion  # noqa: F401
except ImportError:
    from packaging.version import Version as LooseVersion

    # Cria módulo fake distutils.version para bibliotecas que ainda usam
    distutils_version = types.ModuleType("distutils.version")
    distutils_version.LooseVersion = LooseVersion
    sys.modules["distutils"] = types.ModuleType("distutils")
    sys.modules["distutils.version"] = distutils_version

import flet as ft
import asyncio
import os
import logging
from datetime import datetime

# Configura logging para arquivo (útil para debug em PCs sem console)
LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA", "."), "AutoNfe", "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, f"app_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
LOG_KEEP_DAYS = 30

# Um arquivo por abertura do app: apaga os mais antigos para a pasta não crescer sem fim
for _name in os.listdir(LOG_DIR):
    _path = os.path.join(LOG_DIR, _name)
    try:
        if _name.endswith(".log") and (
            datetime.now().timestamp() - os.path.getmtime(_path) > LOG_KEEP_DAYS * 86400
        ):
            os.remove(_path)
    except OSError:
        pass  # Em uso por outra cópia do app, por exemplo

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),  # Também mostra no console se disponível
    ],
)
logger = logging.getLogger(__name__)
logger.info(f"=== App iniciando - Log: {LOG_FILE} ===")

try:
    logger.info("Importando config.paths...")
    from config.paths import (
        APPDATA_DIR,
        PROFILE_PATH,
        EMPRESAS_NFSE_PATH,
        EMPRESAS_NFE_PATH,
    )

    logger.info("Importando config.template_utils...")
    from config.template_utils import ensure_config_file, remove_sample_companies
    from config.credentials import migrate_plaintext_passwords

    logger.info(f"APPDATA_DIR: {APPDATA_DIR}")

    logger.info("Importando views...")
    from shell import build_shell

    logger.info("Views importadas com sucesso")

    logger.info("Importando auto_nfe...")
    from auto_nfe import ClientNfe

    logger.info("auto_nfe importado com sucesso")

except Exception as e:
    logger.exception(f"ERRO FATAL durante imports: {e}")
    raise


async def main(page: ft.Page):
    # --- Configurações ---
    # Garante que arquivos de configuração existam no AppData
    os.makedirs(APPDATA_DIR, exist_ok=True)

    # Cria configs a partir dos templates se não existirem
    if ensure_config_file(PROFILE_PATH, "profile_template.toml"):
        logger.info(f"Criado: {PROFILE_PATH}")
    if ensure_config_file(EMPRESAS_NFSE_PATH, "empresas_nfse_template.toml"):
        logger.info(f"Criado: {EMPRESAS_NFSE_PATH}")
    if ensure_config_file(EMPRESAS_NFE_PATH, "empresas_nfe_template.toml"):
        logger.info(f"Criado: {EMPRESAS_NFE_PATH}")

    # Empresas de exemplo de versões antigas não devem ir para a consulta
    for path in (EMPRESAS_NFSE_PATH, EMPRESAS_NFE_PATH):
        removed = remove_sample_companies(path)
        if removed:
            logger.info(f"{removed} empresa(s) de exemplo removida(s) de {path}")

    # Senhas saem dos .toml e vão para o Gerenciador de Credenciais do Windows
    moved = migrate_plaintext_passwords(PROFILE_PATH, EMPRESAS_NFE_PATH)
    if moved:
        logger.info(f"{moved} senha(s) movida(s) para o Gerenciador de Credenciais")

    build_shell(page, LOG_DIR)
    logger.info("Inicializando aplicação...")


try:
    logger.info("Iniciando ft.run()...")
    ft.run(main=main, assets_dir="assets")
except Exception as e:
    logger.exception(f"ERRO FATAL em ft.run(): {e}")
    raise
