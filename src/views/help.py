"""Tela "Como usar": ensina as duas rotinas do app, passo a passo.

Os passos são desenhados como linhas de um livro fiscal: uma coluna estreita
com o número da linha, separada por uma pauta, e o texto ao lado. Os nomes
de botões e campos aparecem em negrito, exatamente como estão nas telas.
"""

import logging
import os
import re
import webbrowser
from pathlib import Path
from typing import Callable

import flet as ft

import theme as t
from components.run_ledger import _stamp
from config.paths import TUTORIAL_PATH

logger = logging.getLogger(__name__)

# Índices das telas no trilho (ver shell.py)
NFE_SCREEN = 0
NFSE_SCREEN = 1


def _rich(text: str, size: int = t.SIZE_BODY, color: str = t.INK) -> ft.Text:
    """Texto em que **trecho** vira negrito (nomes de botões e campos)."""
    spans = []
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not part:
            continue
        style = ft.TextStyle(weight=ft.FontWeight.W_600) if i % 2 else None
        spans.append(ft.TextSpan(part, style=style))
    return ft.Text(spans=spans, size=size, color=color, selectable=True)


def _steps(items: list[str]) -> ft.Container:
    """Passos numerados como linhas de um livro fiscal."""
    rows = []
    for number, text in enumerate(items, 1):
        rows.append(
            ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Text(
                                str(number),
                                font_family=t.DISPLAY,
                                size=18,
                                weight=ft.FontWeight.W_600,
                                color=t.LEDGER,
                            ),
                            width=48,
                            alignment=ft.Alignment.TOP_CENTER,
                            padding=ft.Padding(left=0, right=0, top=12, bottom=12),
                        ),
                        # A pauta vertical fica no texto, que é sempre a célula
                        # mais alta da linha
                        ft.Container(
                            content=_rich(text),
                            expand=True,
                            padding=ft.Padding(left=16, right=16, top=14, bottom=14),
                            border=ft.Border(left=ft.BorderSide(1, t.RULE)),
                        ),
                    ],
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                border=ft.Border(top=ft.BorderSide(1, t.RULE)) if number > 1 else None,
            )
        )
    return ft.Container(
        # STRETCH: cada linha ocupa a largura toda, e a pauta vai de ponta a ponta
        content=ft.Column(rows, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        bgcolor=t.SHEET,
        border=ft.Border.all(1, t.RULE),
        border_radius=8,
    )


def _open_tutorial(e=None):
    """Abre o vídeo no programa de vídeo do Windows, ou no navegador se não houver."""
    try:
        os.startfile(TUTORIAL_PATH)  # noqa: S606 - abre o player padrão do Windows
    except OSError:
        logger.exception("Não foi possível abrir o vídeo no player padrão")
        webbrowser.open(Path(TUTORIAL_PATH).as_uri())


def _video() -> ft.Container:
    """Linha clicável do vídeo: a imagem com o botão de tocar e o que ele mostra."""
    cover = ft.Stack(
        [
            ft.Image(src="tutorial.png", width=256, height=144, fit=ft.BoxFit.COVER),
            ft.Container(
                content=ft.Container(
                    content=ft.Icon(ft.Icons.PLAY_ARROW, color=t.SHEET, size=34),
                    bgcolor=t.LEDGER,
                    border_radius=28,
                    width=56,
                    height=56,
                    alignment=ft.Alignment.CENTER,
                ),
                width=256,
                height=144,
                alignment=ft.Alignment.CENTER,
            ),
        ],
        width=256,
        height=144,
    )
    return ft.Container(
        content=ft.Row(
            [
                ft.Container(
                    cover,
                    border=ft.Border.all(1, t.RULE),
                    border_radius=6,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                ),
                ft.Column(
                    [
                        t.section("Veja em 1 minuto e meio"),
                        t.hint(
                            "O caminho completo das duas rotinas, com narração e legendas. "
                            "Abre no programa de vídeo do Windows."
                        ),
                        ft.Row([t.KeyButton("Assistir ao vídeo", on_click=_open_tutorial)]),
                    ],
                    spacing=10,
                    expand=True,
                ),
            ],
            spacing=20,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=t.SHEET,
        border=ft.Border.all(1, t.RULE),
        border_radius=8,
        padding=16,
        ink=True,
        on_click=_open_tutorial,
    )


def _block(heading: str, intro: str | None, body: ft.Control, action: ft.Control | None = None):
    """Seção da página: título, frase de abertura, conteúdo e atalho."""
    header = [t.section(heading)]
    if intro:
        header.append(_rich(intro, color=t.MUTED))
    controls = [ft.Column(header, spacing=4), body]
    if action:
        controls.append(action)
    return ft.Column(controls, spacing=12)


def _legend() -> ft.Container:
    """Os carimbos do registro de execução e o que fazer com cada um."""
    meanings = [
        ("baixado", "O arquivo está na pasta. Nada a fazer."),
        (
            "resumo",
            "A SEFAZ entregou só o resumo da nota. O XML completo costuma ser "
            "liberado alguns dias depois da ciência: rode a planilha de novo mais tarde.",
        ),
        ("sem_notas", "A empresa não teve notas no período escolhido."),
        (
            "invalida",
            "A chave não tem 44 dígitos ou algum número foi digitado errado (o último "
            "dígito confere os outros). Corrija; chaves inválidas não gastam consultas.",
        ),
        ("erro", "O motivo aparece na própria linha. Veja **Quando algo dá errado**, abaixo."),
    ]
    rows = []
    for i, (status, meaning) in enumerate(meanings):
        rows.append(
            ft.Container(
                content=ft.Row(
                    [
                        ft.Container(_stamp(status), width=100),
                        ft.Container(_rich(meaning), expand=True),
                    ],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding(left=16, right=16, top=12, bottom=12),
                border=ft.Border(top=ft.BorderSide(1, t.RULE)) if i else None,
            )
        )
    return ft.Container(
        # STRETCH: cada linha ocupa a largura toda, e a pauta vai de ponta a ponta
        content=ft.Column(rows, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        bgcolor=t.SHEET,
        border=ft.Border.all(1, t.RULE),
        border_radius=8,
    )


def _problems() -> ft.Container:
    """Mensagens de erro mais comuns, cada uma com a solução."""
    cases = [
        (
            "Não foi possível abrir o certificado. Confira a senha.",
            "A senha não é a desse arquivo .pfx, ou o certificado venceu. Corrija em "
            "**Editar empresas**, na tela NF-e de entrada.",
        ),
        (
            "Linha 4: algum número foi digitado errado",
            "Aparece embaixo da caixa de chaves. Confira a chave dessa linha no DANFE; "
            "um número trocado é o mais comum. Uma chave a mais ou a menos também é "
            "avisada aqui, antes de gastar consultas.",
        ),
        (
            "A planilha não tem a coluna 'CHAVE DE ACESSO' nas primeiras 16 linhas.",
            "Renomeie o cabeçalho da coluna das chaves para **CHAVE DE ACESSO** e rode "
            "de novo, ou copie a coluna e cole em **Digitar ou colar**.",
        ),
        (
            "O e-Nota não aceitou o login.",
            "Confira usuário e senha em **Editar acesso salvo**, na tela NFS-e. "
            "Se a senha foi trocada no portal, troque aqui também.",
        ),
        (
            "Empresa X: CNPJ com algum número errado",
            "Aparece ao salvar a lista de empresas. Os dois últimos dígitos do CNPJ/CPF "
            "conferem os outros, então algum número foi trocado. Confira no cartão CNPJ.",
        ),
        (
            "Um download está em andamento",
            "Aparece ao fechar a janela no meio de um download. **Cancelar e fechar** para "
            "o download; o que já foi baixado continua na pasta.",
        ),
        (
            "Não foi possível confirmar o relatório desta empresa; confira a pasta.",
            "O app só dá o nome da empresa a um arquivo depois de ler a empresa e o "
            "período escritos nele. Quando não consegue, deixa o nome que veio do "
            "portal. Abra o arquivo listado e renomeie à mão.",
        ),
        (
            "A exportação não terminou em 3 minutos.",
            "O e-Nota ainda está gerando os XMLs. Entre no portal mais tarde e baixe "
            "em **Processos**.",
        ),
        (
            "Limite de 20 consultas por hora da SEFAZ atingido. Retomando às 14:05.",
            "Não é erro: deixe o app aberto e ele continua sozinho no horário mostrado. "
            "O mesmo vale para \"consumo indevido\", quando a SEFAZ pede uma pausa.",
        ),
    ]
    rows = []
    for i, (message, fix) in enumerate(cases):
        rows.append(
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text(
                            message,
                            font_family=t.DISPLAY,
                            size=t.SIZE_BODY,
                            weight=ft.FontWeight.W_600,
                            color=t.STAMP,
                            selectable=True,
                        ),
                        _rich(fix, color=t.INK),
                    ],
                    spacing=4,
                ),
                padding=ft.Padding(left=16, right=16, top=14, bottom=14),
                border=ft.Border(top=ft.BorderSide(1, t.RULE)) if i else None,
            )
        )
    return ft.Container(
        # STRETCH: cada linha ocupa a largura toda, e a pauta vai de ponta a ponta
        content=ft.Column(rows, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        bgcolor=t.SHEET,
        border=ft.Border.all(1, t.RULE),
        border_radius=8,
    )


class HelpPanel(ft.Column):
    """Página de ajuda, com atalhos para as telas que ela explica."""

    def __init__(self, go_to: Callable[[int], None]):
        """
        Args:
            go_to: Abre a tela de índice dado no trilho de navegação.
        """
        super().__init__(spacing=36)

        def go_button(text: str, index: int) -> ft.Control:
            return ft.Row(
                [t.quiet_button(text, icon=ft.Icons.ARROW_FORWARD, on_click=lambda e: go_to(index))]
            )

        self.controls = [
            ft.Column(
                [
                    t.title("Como usar"),
                    t.hint(
                        "O Auto NFe baixa notas de muitas empresas de uma vez: NF-e de "
                        "entrada pela SEFAZ e NFS-e pelo portal e-Nota. Prepare as "
                        "empresas uma vez e, depois, cada rotina leva poucos cliques."
                    ),
                ],
                spacing=6,
            ),
            _video(),
            _block(
                "Na primeira vez",
                "Cadastre os dados de cada cliente. O app lembra de tudo nas próximas vezes.",
                _steps(
                    [
                        "Em **NF-e de entrada**, clique em **Editar empresas** e adicione uma "
                        "linha por cliente: nome, CNPJ/CPF, o certificado A1 (.pfx), a senha "
                        "do certificado e a pasta onde salvar os XMLs. Se o cliente manda "
                        "as chaves em planilha, escolha também a planilha. Clique em qualquer "
                        "ponto da linha para abrir a janela de escolha.",
                        "Em **NFS-e**, clique em **Editar acesso salvo** e informe o usuário e "
                        "a senha do escritório no e-Nota e a pasta onde salvar os arquivos.",
                        "Ainda em **NFS-e**, clique em **Editar lista** e cadastre as empresas "
                        "com o CNPJ/CPF igual ao do e-Nota.",
                        "As senhas ficam no **Gerenciador de Credenciais do Windows**, protegidas "
                        "pela sua conta, e não em arquivos. Só quem entra no seu usuário do "
                        "Windows tem acesso a elas.",
                    ]
                ),
            ),
            _block(
                "Baixar NF-e de entrada",
                "Baixa o XML de cada chave de acesso, registrando a ciência da operação na "
                "SEFAZ. As chaves podem ser digitadas no app ou vir de uma planilha.",
                _steps(
                    [
                        "No campo **Empresa**, escolha o cliente. Certificado, senha e pasta são "
                        "preenchidos com o cadastro; troque o que precisar só para esta vez.",
                        "Em **Chaves de acesso**, use **Digitar ou colar** e escreva uma chave "
                        "por linha, com ou sem espaços. Também dá para colar uma coluna do "
                        "Excel ou de um e-mail, ou ler o código de barras do DANFE com o "
                        "leitor. Embaixo da caixa aparece quantas chaves estão prontas.",
                        "Se as chaves estão numa planilha, use **Planilha** e escolha o "
                        "arquivo. Ela precisa de uma coluna chamada **CHAVE DE ACESSO**; o "
                        "cabeçalho pode estar em qualquer uma das primeiras linhas.",
                        "Clique em **Baixar XMLs**. Cada chave aparece no registro abaixo do "
                        "botão, com um carimbo dizendo o que aconteceu.",
                        "A SEFAZ permite 20 consultas por hora. Com mais chaves que isso, o app "
                        "mostra a hora em que continua e retoma sozinho: deixe-o aberto.",
                        "No fim, clique em **Abrir pasta**. Junto dos XMLs fica a pasta "
                        "**planilhas_relacao**, com a planilha de resultado de cada chave.",
                    ]
                ),
                go_button("Ir para NF-e de entrada", NFE_SCREEN),
            ),
            _block(
                "Baixar NFS-e do e-Nota",
                "Entra no e-Nota com o usuário do escritório e baixa, de cada empresa marcada, "
                "o relatório de notas em PDF e as notas em XML.",
                _steps(
                    [
                        "Confira o **Acesso ao e-Nota**. Ele vem preenchido com o acesso salvo.",
                        "Escolha o **Período**. **Mês passado** já vem marcado, porque é o "
                        "período do fechamento; use **Este mês** ou clique numa data para "
                        "abrir o calendário.",
                        "Marque as **Empresas**. **Marcar todas** e **Limpar** ajudam em listas "
                        "longas, e a seleção fica guardada para a próxima vez.",
                        "Em **O que baixar**, escolha **Relatório de notas (PDF)**, **Notas em "
                        "XML** ou os dois.",
                        "Clique em **Baixar do e-Nota**. O Chrome abre e trabalha sozinho: não "
                        "clique nele até o registro dizer que terminou. Os XMLs levam alguns "
                        "minutos, porque o portal precisa gerá-los.",
                        "Cada arquivo é conferido pela empresa e pelo período escritos nele e "
                        "salvo como **relatorio nfse 11-2026 - Empresa.pdf** ou **nota nfse "
                        "11-2026 - Empresa.zip**.",
                    ]
                ),
                go_button("Ir para NFS-e", NFSE_SCREEN),
            ),
            _block(
                "Entender o resultado",
                "Cada linha do registro recebe um carimbo. Se precisar parar, use "
                "**Cancelar**: o que já foi baixado continua na pasta.",
                _legend(),
            ),
            _block(
                "Quando algo dá errado",
                "A mensagem aparece em vermelho no registro ou embaixo do campo com problema.",
                _problems(),
            ),
            _block(
                "Usar com um assistente de IA",
                "Um assistente que roda comandos neste computador, como o Claude Code, pode "
                "fazer os downloads com as empresas e senhas já salvas aqui.",
                _steps(
                    [
                        "Peça, por exemplo: **Use o comando autonfe para baixar as NFS-e de "
                        "novembro. Leia antes o autonfe guia.**",
                        "Antes de baixar, o assistente consegue mostrar o plano: empresas, "
                        "período e pasta. Confira antes de autorizar.",
                        "O assistente não recebe as senhas. O limite de 20 consultas por hora "
                        "da SEFAZ é dividido entre ele e o app, e os dois não baixam o mesmo "
                        "tipo de nota ao mesmo tempo.",
                    ]
                ),
            ),
            _block(
                "Ainda com dúvida",
                None,
                _rich(
                    "Clique em **Abrir pasta de logs**, no canto inferior esquerdo, e envie "
                    "o arquivo mais recente para quem dá suporte ao app. Cada vez que o app "
                    "abre, ele cria um arquivo novo com cada passo; os de mais de 30 dias "
                    "são apagados sozinhos.",
                    color=t.MUTED,
                ),
            ),
        ]
