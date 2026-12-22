"""Lê chaves de acesso digitadas, coladas ou lidas por leitor de código de barras.

Aceita uma chave por linha, com ou sem espaços (como vem impressa no DANFE),
e também listas separadas por vírgula, ponto e vírgula ou tabulação (colar
uma coluna ou linha do Excel). Linhas sem nenhum número, como um cabeçalho
copiado junto, são ignoradas.
"""

import re
from dataclasses import dataclass, field

from auto_nfe.utils.utils import chave_nfe_valida


@dataclass
class ChavesLidas:
    validas: list[str] = field(default_factory=list)
    # (número da linha, motivo)
    problemas: list[tuple[int, str]] = field(default_factory=list)
    repetidas: int = 0


def ler_chaves(texto: str) -> ChavesLidas:
    """Separa as chaves válidas, os erros (com a linha) e as repetidas."""
    lidas = ChavesLidas()
    vistas: set[str] = set()

    for numero, linha in enumerate((texto or "").splitlines(), 1):
        for pedaco in re.split(r"[,;\t]", linha):
            digitos = re.sub(r"\D", "", pedaco)
            if not digitos:
                continue

            # Duas ou mais chaves coladas na mesma linha, separadas só por espaço
            if len(digitos) > 44 and len(digitos) % 44 == 0:
                candidatas = [digitos[i:i + 44] for i in range(0, len(digitos), 44)]
            else:
                candidatas = [digitos]

            for chave in candidatas:
                if len(chave) != 44:
                    lidas.problemas.append(
                        (numero, f"tem {len(chave)} dígitos em vez de 44")
                    )
                elif not chave_nfe_valida(chave):
                    lidas.problemas.append(
                        (numero, "algum número foi digitado errado")
                    )
                elif chave in vistas:
                    lidas.repetidas += 1
                else:
                    vistas.add(chave)
                    lidas.validas.append(chave)
    return lidas


def resumo(lidas: ChavesLidas) -> str:
    """Frase curta para mostrar embaixo da caixa de chaves."""
    n = len(lidas.validas)
    partes = [
        "Nenhuma chave ainda" if n == 0
        else "1 chave pronta" if n == 1
        else f"{n} chaves prontas"
    ]
    if lidas.problemas:
        linhas = sorted({linha for linha, _ in lidas.problemas})
        partes.append(
            f"Confira a linha {linhas[0]}" if len(linhas) == 1
            else f"Confira as linhas {', '.join(map(str, linhas[:-1]))} e {linhas[-1]}"
        )
    if lidas.repetidas:
        partes.append(
            "1 repetida será consultada uma vez só" if lidas.repetidas == 1
            else f"{lidas.repetidas} repetidas serão consultadas uma vez só"
        )
    if n > 20:
        horas = (n - 1) // 20
        partes.append(
            f"Como a SEFAZ libera 20 consultas por hora, leva cerca de {horas} hora"
            + ("s" if horas > 1 else "") + " a mais"
        )
    return ". ".join(partes) + "."
