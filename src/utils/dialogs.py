"""Fechamento de diálogos."""

import flet as ft


def close_dialog(dialog: ft.DialogControl) -> None:
    """Fecha este diálogo, mesmo que um aviso (SnackBar) esteja por cima.

    page.pop_dialog() fecha o último que foi aberto. Com um aviso de erro ainda
    na tela, ele fecharia o aviso e deixaria o editor aberto.
    """
    if dialog.open:
        dialog.open = False
        dialog.update()
