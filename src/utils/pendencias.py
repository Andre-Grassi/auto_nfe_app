"""Texto que diz ao usuário o que ainda falta preencher num formulário."""


def frase_do_que_falta(items: list[tuple[str, str]]) -> str:
    """Monta a frase mostrada ao lado do botão de baixar.

    Args:
        items: Pares (nome curto, ação), na ordem do formulário.

    Returns:
        "" sem pendências; "Falta <ação>" com uma; "Faltam: a, b e c" com várias.
    """
    if not items:
        return ""
    if len(items) == 1:
        return f"Falta {items[0][1]}"
    names = [name for name, _ in items]
    return f"Faltam: {', '.join(names[:-1])} e {names[-1]}"
