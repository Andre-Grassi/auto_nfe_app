"""
Tokens visuais do app: o "livro fiscal".

A identidade vem do material de trabalho do contador: o papel verde-claro
pautado dos livros fiscais, a tinta azul-petróleo e o vermelho do carimbo.
"""

import flet as ft

# ====== Cores ======
PAPER = "#EEF2EC"  # Fundo: papel de livro fiscal
SHEET = "#FAFBF8"  # Superfície dos formulários
INK = "#1C2A36"  # Texto principal: tinta azul-petróleo
MUTED = "#5B6B66"  # Texto secundário
RULE = "#B9CBBE"  # Pauta do livro: bordas e divisórias
LEDGER = "#1E5A47"  # Verde-livro: ações principais e seleção
LEDGER_SOFT = "#DCE8E0"  # Fundo do item selecionado
STAMP = "#A3291F"  # Carimbo: erros e cancelamento
AMBER = "#A8700F"  # Espera da SEFAZ e "só resumo"

# ====== Tipografia ======
# Bahnschrift (DIN) acompanha o Windows 10/11: é a letra dos formulários.
DISPLAY = "Bahnschrift"
BODY = "Segoe UI"

# Escala tipográfica (razão ~1.25)
SIZE_TITLE = 28
SIZE_SECTION = 17
SIZE_BODY = 14
SIZE_SMALL = 12

# ====== Espaçamento ======
GAP = 8
CONTENT_MAX_WIDTH = 860


def build_theme() -> ft.Theme:
    """Tema Material ajustado para a paleta do livro fiscal."""
    return ft.Theme(
        font_family=BODY,
        color_scheme=ft.ColorScheme(
            primary=LEDGER,
            on_primary=SHEET,
            secondary=LEDGER,
            surface=SHEET,
            on_surface=INK,
            on_surface_variant=MUTED,
            outline=RULE,
            outline_variant=RULE,
            error=STAMP,
            surface_container_high=PAPER,
            surface_container_highest=PAPER,
        ),
    )


def title(text: str) -> ft.Text:
    """Título de tela."""
    return ft.Text(
        text, size=SIZE_TITLE, font_family=DISPLAY, weight=ft.FontWeight.W_600, color=INK
    )


def section(text: str) -> ft.Text:
    """Título de seção dentro de uma tela."""
    return ft.Text(
        text, size=SIZE_SECTION, font_family=DISPLAY, weight=ft.FontWeight.W_600, color=INK
    )


def hint(text: str) -> ft.Text:
    """Texto explicativo em cinza."""
    return ft.Text(text, size=SIZE_BODY, color=MUTED)


def text_field(label: str, **kwargs) -> ft.TextField:
    """Campo de texto padrão: preenchido, sem contorno pesado."""
    defaults = dict(
        label=label,
        filled=True,
        fill_color=SHEET,
        border=ft.InputBorder.OUTLINE,
        border_color=RULE,
        focused_border_color=LEDGER,
        border_radius=6,
        dense=True,
        text_size=SIZE_BODY,
        label_style=ft.TextStyle(color=MUTED),
        cursor_color=LEDGER,
    )
    defaults.update(kwargs)
    return ft.TextField(**defaults)


def primary_button(text: str, icon=None, on_click=None) -> ft.FilledButton:
    """Botão da ação principal da tela."""
    return ft.FilledButton(
        content=ft.Text(text, font_family=DISPLAY, size=15, weight=ft.FontWeight.W_600),
        icon=icon,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DISABLED: RULE, ft.ControlState.DEFAULT: LEDGER},
            color={ft.ControlState.DISABLED: MUTED, ft.ControlState.DEFAULT: SHEET},
            shape=ft.RoundedRectangleBorder(radius=6),
            padding=ft.Padding(left=22, right=22, top=16, bottom=16),
        ),
    )


def quiet_button(text: str, icon=None, on_click=None, color: str = LEDGER) -> ft.TextButton:
    """Ação secundária, sem preenchimento."""
    return ft.TextButton(
        content=ft.Text(text, color=color),
        icon=icon,
        icon_color=color,
        on_click=on_click,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
    )


def sheet(content: ft.Control, padding: int = 20) -> ft.Container:
    """Folha: superfície clara onde fica o formulário."""
    return ft.Container(
        content=content,
        bgcolor=SHEET,
        border=ft.Border.all(1, RULE),
        border_radius=8,
        padding=padding,
    )
