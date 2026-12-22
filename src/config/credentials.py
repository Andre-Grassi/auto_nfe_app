"""
Senhas no Gerenciador de Credenciais do Windows.

As senhas (do e-Nota e dos certificados) não ficam mais nos arquivos .toml:
ficam no cofre do Windows do usuário, que é criptografado pela conta dele.
Os .toml guardam só caminhos, nomes e CNPJs.

Chaves usadas:
    enota                      senha do usuário do e-Nota
    certificado:<cnpj_cpf>     senha do certificado A1 da empresa (só dígitos)
"""

import logging
import re

logger = logging.getLogger(__name__)

SERVICE = "AutoNFe"

# Valores de exemplo dos modelos: não são senhas de verdade
PLACEHOLDERS = {"", "SUA_SENHA_NFSE", "SENHA_DO_CERTIFICADO_AQUI"}

_backend = None


def _get_backend():
    """Usa o cofre do Windows diretamente.

    A detecção automática do keyring depende de metadados de pacote que
    podem faltar no app empacotado pelo Flet; escolher o backend explícito
    evita cair no backend "nulo" sem aviso.
    """
    global _backend
    if _backend is None:
        from keyring.backends.Windows import WinVaultKeyring

        _backend = WinVaultKeyring()
    return _backend


def certificate_key(cnpj_cpf: str) -> str | None:
    """Chave da senha do certificado de uma empresa (None sem CNPJ/CPF)."""
    # Mantém letras: o CNPJ alfanumérico (desde julho de 2026) tem letras.
    # Para CNPJ/CPF só com números, a chave é a mesma de antes.
    doc = re.sub(r"[^0-9A-Za-z]", "", str(cnpj_cpf or "")).upper()
    return f"certificado:{doc}" if doc else None


ENOTA_KEY = "enota"


def get_secret(key: str | None) -> str:
    """Lê uma senha do cofre. Devolve "" se não existir ou houver erro."""
    if not key:
        return ""
    try:
        return _get_backend().get_password(SERVICE, key) or ""
    except Exception:
        logger.exception("Não foi possível ler a senha '%s' do cofre do Windows", key)
        return ""


def set_secret(key: str | None, value: str) -> bool:
    """Grava (ou apaga, se vazio) uma senha no cofre.

    Returns:
        True se gravou; False se o cofre não está disponível.
    """
    if not key:
        return False
    try:
        if value:
            _get_backend().set_password(SERVICE, key, value)
        else:
            delete_secret(key)
        return True
    except Exception:
        logger.exception("Não foi possível gravar a senha '%s' no cofre do Windows", key)
        return False


def delete_secret(key: str | None) -> None:
    """Apaga uma senha do cofre, se existir."""
    if not key:
        return
    try:
        _get_backend().delete_password(SERVICE, key)
    except Exception:
        pass  # Já não existe


def is_real_password(value) -> bool:
    """True se o valor parece uma senha de verdade (não vazio nem exemplo)."""
    return str(value or "") not in PLACEHOLDERS


def migrate_plaintext_passwords(profile_path: str, empresas_nfe_path: str) -> int:
    """Move senhas que ainda estão em texto puro nos .toml para o cofre.

    Roda na abertura do app. Cada senha só é apagada do arquivo depois de
    gravada com sucesso no cofre; se o cofre falhar, nada se perde.

    Returns:
        Quantas senhas foram movidas.
    """
    import tomllib

    import tomli_w

    moved = 0

    def move(record: dict, field: str, key: str | None) -> bool:
        nonlocal moved
        value = record.get(field)
        if not key or not is_real_password(value):
            return False
        if set_secret(key, str(value)):
            record[field] = ""
            moved += 1
            return True
        return False

    # profile.toml: senha do e-Nota e a seção [nfe] antiga
    try:
        with open(profile_path, "rb") as f:
            profile = tomllib.load(f)
        changed = move(profile.get("nfse", {}), "senha", ENOTA_KEY)
        nfe = profile.get("nfe", {})
        changed |= move(nfe, "senha", certificate_key(nfe.get("cnpj_cpf", "")))
        if changed:
            with open(profile_path, "wb") as f:
                tomli_w.dump(profile, f)
    except FileNotFoundError:
        pass
    except Exception:
        logger.exception("Falha ao migrar senhas de %s", profile_path)

    # empresas_nfe.toml: senha do certificado de cada empresa
    try:
        with open(empresas_nfe_path, "rb") as f:
            empresas = tomllib.load(f)
        changed = False
        for row in empresas.get("empresas", []):
            changed |= move(row, "senha", certificate_key(row.get("cnpj_cpf", "")))
        if changed:
            with open(empresas_nfe_path, "wb") as f:
                tomli_w.dump(empresas, f)
    except FileNotFoundError:
        pass
    except Exception:
        logger.exception("Falha ao migrar senhas de %s", empresas_nfe_path)

    return moved
