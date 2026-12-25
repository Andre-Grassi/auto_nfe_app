"""Conferência de CNPJ e CPF pelos dígitos verificadores.

Pega erros de digitação no cadastro, antes de virarem "CNPJ não aparece na
lista" no e-Nota ou rejeição na SEFAZ. Aceita o CNPJ alfanumérico (letras nas
12 primeiras posições, emitido desde julho de 2026), em que cada caractere
vale o código ASCII menos 48.
"""

import re

_CNPJ = re.compile(r"^[0-9A-Z]{12}[0-9]{2}$")


def normalizar(valor: str) -> str:
    """Tira pontos, barras, traços e espaços; deixa letras em maiúscula."""
    return re.sub(r"[^0-9A-Za-z]", "", str(valor or "")).upper()


def linha_em_branco(empresa: dict) -> bool:
    """True se a linha não tem nome nem CNPJ/CPF: não é uma empresa."""
    return not (str(empresa.get("nome") or "").strip() or normalizar(empresa.get("cnpj_cpf", "")))


def _dv(base: str, pesos: list[int]) -> int:
    total = sum((ord(c) - 48) * p for c, p in zip(base, pesos))
    resto = total % 11
    return 0 if resto < 2 else 11 - resto


def cnpj_valido(cnpj: str) -> bool:
    cnpj = normalizar(cnpj)
    if not _CNPJ.match(cnpj) or len(set(cnpj)) == 1:
        return False
    pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = _dv(cnpj[:12], pesos)
    d2 = _dv(cnpj[:12] + str(d1), [6] + pesos)
    return cnpj[12:] == f"{d1}{d2}"


def cpf_valido(cpf: str) -> bool:
    cpf = normalizar(cpf)
    if not re.fullmatch(r"\d{11}", cpf) or len(set(cpf)) == 1:
        return False
    d1 = _dv(cpf[:9], list(range(10, 1, -1)))
    d2 = _dv(cpf[:10], list(range(11, 1, -1)))
    return cpf[9:] == f"{d1}{d2}"


def erro_documento(valor: str) -> str | None:
    """Mensagem de erro para um CNPJ/CPF, ou None se estiver certo."""
    doc = normalizar(valor)
    if not doc:
        return "Preencha o CNPJ ou CPF"
    if len(doc) == 11 and doc.isdigit():
        return None if cpf_valido(doc) else "CPF com algum número errado"
    if len(doc) == 14:
        return None if cnpj_valido(doc) else "CNPJ com algum número errado"
    return "Use 11 dígitos (CPF) ou 14 (CNPJ)"
