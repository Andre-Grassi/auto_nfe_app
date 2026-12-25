"""Empresas e acessos salvos no app, sem depender da interface."""

import tomllib

from config import credentials
from config.paths import EMPRESAS_NFE_PATH, EMPRESAS_NFSE_PATH, PROFILE_PATH
from config.template_utils import SAMPLE_COMPANIES
from utils.documentos import linha_em_branco, normalizar

# CNPJ do modelo criado na primeira execução: não é uma empresa de verdade
_PLACEHOLDER_CNPJ = "00000000000000"


def _read(path: str) -> dict:
    """Lê um .toml. Ainda não criado conta como vazio.

    Raises:
        tomllib.TOMLDecodeError: Se o arquivo estiver danificado.
    """
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}


def _companies(path: str) -> list[dict]:
    return [
        row
        for row in _read(path).get("empresas", [])
        if normalizar(row.get("cnpj_cpf", "")) != _PLACEHOLDER_CNPJ
        and (str(row.get("nome", "")), str(row.get("cnpj_cpf", ""))) not in SAMPLE_COMPANIES
        and not linha_em_branco(row)
    ]


def empresas_nfe() -> list[dict]:
    """Empresas da tela NF-e: nome, cnpj_cpf, certificado, planilha e pasta."""
    return _companies(EMPRESAS_NFE_PATH)


def empresas_nfse() -> list[dict]:
    """Empresas da tela NFS-e: nome, cnpj_cpf e selecionada."""
    return _companies(EMPRESAS_NFSE_PATH)


def senha_certificado(empresa: dict) -> str:
    """Senha do certificado, do cofre do Windows ("" se não estiver salva)."""
    saved = credentials.get_secret(credentials.certificate_key(empresa.get("cnpj_cpf", "")))
    old = empresa.get("senha", "")  # O .toml antigo pode ainda ter uma
    return saved or (old if credentials.is_real_password(old) else "")


def acesso_enota() -> dict:
    """Usuário, senha e pasta do e-Nota; "" no que não estiver salvo."""
    data = _read(PROFILE_PATH).get("nfse", {})

    def real(key: str, placeholder: str) -> str:
        value = str(data.get(key) or "")
        # Ignora os valores e caminhos de exemplo do modelo
        return "" if value == placeholder or value.startswith("C:\\caminho") else value

    return {
        "usuario": real("usuario", "SEU_USUARIO_NFSE"),
        "senha": credentials.get_secret(credentials.ENOTA_KEY)
        or real("senha", "SUA_SENHA_NFSE"),
        "pasta": real("pasta_relatorio", ""),
    }
