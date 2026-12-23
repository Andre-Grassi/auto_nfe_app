"""Monta a janela principal: trilho de navegação + telas."""

import logging
import os

import flet as ft

import theme as t
from components.toast import ToastManager
from utils.dialogs import close_dialog
from views.nfe import NfePanel
from views.help import HelpPanel
from views.nfse import NfsePanel


def build_shell(page: ft.Page, log_dir: str) -> ft.Control:
    """Configura a página e devolve o controle raiz (já adicionado à página).

    Args:
        page: Página do Flet.
        log_dir: Pasta aberta pelo botão "Abrir pasta de logs".
    """
    # --- Janela ---
    page.title = "Auto NFe"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = t.build_theme()
    # Calendário e textos do próprio Flet em português
    brasil = ft.Locale("pt", "BR")
    page.locale_configuration = ft.LocaleConfiguration(
        supported_locales=[brasil], current_locale=brasil
    )
    page.bgcolor = t.PAPER
    page.padding = 0
    page.window.min_width = 960
    page.window.min_height = 640

    toast = ToastManager(page)

    # As telas são criadas uma vez e mantidas: trocar de tela não perde
    # o formulário nem abandona um download em andamento.
    panels = [
        (
            "NF-e de entrada",
            "Pela chave de acesso",
            ft.Icons.RECEIPT_LONG_OUTLINED,
            NfePanel(page, toast),
        ),
        (
            "NFS-e",
            "Portal e-Nota (Betha)",
            ft.Icons.DESCRIPTION_OUTLINED,
            NfsePanel(page, toast),
        ),
        (
            "Como usar",
            "Passo a passo",
            ft.Icons.HELP_OUTLINE,
            HelpPanel(go_to=lambda i: select(i)),
        ),
    ]
    selected = {"index": 0}

    content_column = ft.Column(
        [panels[0][3]], scroll=ft.ScrollMode.AUTO, expand=True
    )
    content_holder = ft.Container(
        content=content_column,
        padding=ft.Padding(left=48, right=48, top=40, bottom=40),
        width=t.CONTENT_MAX_WIDTH + 96,
    )

    def nav_item(index: int) -> ft.Container:
        name, subtitle, icon, _panel = panels[index]
        active = index == selected["index"]
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(icon, color=t.SHEET if active else "#9FB3AA", size=20),
                    ft.Column(
                        [
                            ft.Text(
                                name,
                                font_family=t.DISPLAY,
                                size=15,
                                weight=ft.FontWeight.W_600,
                                color=t.SHEET if active else "#C9D6D0",
                            ),
                            ft.Text(subtitle, size=t.SIZE_SMALL, color="#8FA39B"),
                        ],
                        spacing=0,
                    ),
                ],
                spacing=12,
            ),
            padding=ft.Padding(left=16, right=12, top=10, bottom=10),
            border_radius=6,
            bgcolor=t.LEDGER if active else None,
            on_click=lambda e, i=index: select(i),
            ink=True,
        )

    nav_column = ft.Column(spacing=4)

    def render_nav():
        nav_column.controls = [nav_item(i) for i in range(len(panels))]

    def select(index: int):
        selected["index"] = index
        content_column.controls = [panels[index][3]]
        render_nav()
        page.run_task(content_column.scroll_to, offset=0)
        page.update()

    def open_logs(e):
        os.startfile(log_dir)  # noqa: S606 - abre o Explorer no Windows

    render_nav()
    rail = ft.Container(
        width=232,
        bgcolor=t.INK,
        padding=ft.Padding(left=16, right=16, top=28, bottom=20),
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Text(
                        "Auto NFe",
                        font_family=t.DISPLAY,
                        size=24,
                        weight=ft.FontWeight.W_700,
                        color=t.SHEET,
                    ),
                    padding=ft.Padding(left=8, right=0, top=0, bottom=24),
                ),
                nav_column,
                ft.Container(expand=True),
                ft.TextButton(
                    content=ft.Text("Abrir pasta de logs", color="#9FB3AA", size=t.SIZE_SMALL),
                    icon=ft.Icons.ARTICLE_OUTLINED,
                    icon_color="#9FB3AA",
                    on_click=open_logs,
                ),
            ],
            expand=True,
        ),
    )

    def on_resize(e=None):
        # Limita a largura do conteúdo para as linhas não ficarem longas demais
        available = (page.width or 1200) - 232
        content_holder.width = min(t.CONTENT_MAX_WIDTH + 96, max(available, 600))
        page.update()

    page.on_resize = on_resize

    # --- Fechar a janela com download em andamento ---
    # Sem isso a janela some, mas o processo continua rodando escondido até a
    # consulta terminar (até 1 hora numa espera da SEFAZ, ou o Chrome seguindo
    # sozinho no e-Nota), e abrir o app de novo cria uma segunda cópia.
    page.window.prevent_close = True

    def running_panels():
        return [p[3] for p in panels if getattr(p[3], "is_running", False)]

    async def close_window():
        # Não usar window.destroy(): no app compilado ele derruba o processo
        # (0xC000041D) em vez de encerrar
        page.window.on_event = None
        page.window.prevent_close = False
        page.update()
        await page.window.close()

    async def cancel_and_close(e):
        close_dialog(confirm_close)
        for panel in running_panels():
            panel.handle_cancel(None)
        await close_window()

    confirm_close = ft.AlertDialog(
        modal=True,
        title=ft.Text("Um download está em andamento"),
        content=ft.Text(
            "Fechar agora cancela o download. O que já foi baixado continua na pasta."
        ),
        actions=[
            ft.TextButton("Continuar baixando", on_click=lambda e: close_dialog(confirm_close)),
            ft.TextButton(
                content=ft.Text("Cancelar e fechar", color=t.STAMP),
                on_click=cancel_and_close,
            ),
        ],
    )

    async def on_window_event(e):
        if e.type != ft.WindowEventType.CLOSE:
            return
        if running_panels():
            if confirm_close.open:
                return  # Outro clique no X: a pergunta já está na tela
            try:
                page.show_dialog(confirm_close)
                return
            except RuntimeError:
                return  # A pergunta ainda está saindo da tela; o próximo clique abre
            except Exception:
                # Com prevent_close, um erro aqui deixaria a janela sem fechar.
                # Sem poder perguntar, cancela para nada continuar escondido
                logging.getLogger(__name__).exception("Erro ao perguntar antes de fechar")
                for panel in running_panels():
                    panel.handle_cancel(None)
        await close_window()

    page.window.on_event = on_window_event

    root = ft.Row(
        [
            rail,
            ft.Container(
                content=content_holder,
                expand=True,
                alignment=ft.Alignment.TOP_LEFT,
                bgcolor=t.PAPER,
            ),
        ],
        expand=True,
        spacing=0,
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        # Acesso às telas e à navegação (usado em testes visuais)
        data={
            "select": lambda i: select(i),
            "panels": [p[3] for p in panels],
            "on_window_event": on_window_event,
            "cancel_and_close": cancel_and_close,
        },
    )
    page.add(root)
    on_resize()
    return root
