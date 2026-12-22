"""
Registro da execução: uma linha por chave (NF-e) ou empresa (NFS-e),
cada uma com um carimbo do resultado.
"""

import os
from typing import Callable

import flet as ft

import theme as t

# status -> (texto do carimbo, cor)
STATUS_STYLES: dict[str, tuple[str, str]] = {
    "baixado": ("baixado", t.LEDGER),
    "resumo": ("só resumo", t.AMBER),
    "sem_notas": ("sem notas", t.MUTED),
    "invalida": ("inválida", t.MUTED),
    "erro": ("erro", t.STAMP),
}

# Ordem e rótulo das contagens no topo do registro
TALLY_ORDER = [
    ("baixado", "baixados"),
    ("resumo", "só resumo"),
    ("sem_notas", "sem notas"),
    ("erro", "com erro"),
    ("invalida", "inválidas"),
]


def format_chave(chave: str) -> str:
    """Agrupa a chave de acesso em blocos de 4 dígitos, como no DANFE."""
    digits = "".join(ch for ch in chave if ch.isdigit())
    if len(digits) != 44:
        return chave
    return " ".join(digits[i : i + 4] for i in range(0, 44, 4))


def format_cnpj(value: str) -> str:
    """Formata CNPJ/CPF com pontuação, se tiver o tamanho certo."""
    d = "".join(ch for ch in value if ch.isalnum()).upper()
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return value


def _stamp(status: str) -> ft.Container:
    """Carimbo do resultado, levemente inclinado como um carimbo de verdade."""
    label, color = STATUS_STYLES.get(status, (status, t.MUTED))
    return ft.Container(
        content=ft.Text(
            label,
            size=11,
            color=color,
            font_family=t.DISPLAY,
            weight=ft.FontWeight.W_700,
        ),
        border=ft.border.all(1.5, color),
        border_radius=3,
        padding=ft.Padding(left=6, right=6, top=1, bottom=1),
        rotate=ft.Rotate(-0.05),
        width=84,
        alignment=ft.Alignment.CENTER,
    )


class RunLedger(ft.Column):
    """Mostra o andamento e o resultado de cada item de uma execução."""

    def __init__(
        self,
        unit_plural: str,
        format_id: Callable[[str], str] = lambda s: s,
        describe_id: Callable[[str], str] | None = None,
    ):
        """
        Args:
            unit_plural: Nome dos itens no plural (ex.: "chaves", "empresas").
            format_id: Formata o identificador exibido em cada linha.
            describe_id: Texto secundário opcional para cada identificador
                (ex.: nome da empresa a partir do CNPJ).
        """
        super().__init__(spacing=12, visible=False)
        self._unit_plural = unit_plural
        self._format_id = format_id
        self._describe_id = describe_id
        self._counts: dict[str, int] = {}
        self._folder: str | None = None

        self._headline = ft.Text(
            "", size=t.SIZE_SECTION, font_family=t.DISPLAY, weight=ft.FontWeight.W_600, color=t.INK
        )
        self._status = ft.Text("", size=t.SIZE_BODY, color=t.MUTED)
        self._progress = ft.ProgressBar(
            value=0, bar_height=4, color=t.LEDGER, bgcolor=t.RULE, border_radius=2
        )
        self._tallies = ft.Row(spacing=28, wrap=True)
        self._rows = ft.ListView(spacing=0, height=300, auto_scroll=True)
        self._open_folder_btn = t.quiet_button(
            "Abrir pasta", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=self._open_folder
        )
        self._open_folder_btn.visible = False

        self.controls = [
            ft.Row(
                [self._headline, self._open_folder_btn],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            self._progress,
            self._status,
            self._tallies,
            ft.Container(
                content=self._rows,
                border=ft.border.only(top=ft.BorderSide(1, t.RULE)),
            ),
        ]

    # ====== API pública ======

    def start(self, message: str, folder: str | None = None):
        """Limpa o registro e mostra o início de uma nova execução."""
        self._counts = {}
        self._folder = folder
        self._rows.controls.clear()
        self._tallies.controls.clear()
        self._headline.value = "Em andamento"
        self._headline.color = t.INK
        self._status.value = message
        self._status.color = t.MUTED
        self._progress.value = None  # Indeterminado até o primeiro item
        self._progress.visible = True
        self._open_folder_btn.visible = False
        self.visible = True
        self._safe_update()

    def set_progress(self, current: int, total: int):
        """Atualiza a barra e o título com a contagem."""
        self._progress.value = current / total if total else None
        self._headline.value = f"{current} de {total} {self._unit_plural}"
        self._safe_update()

    def set_status(self, message: str, warning: bool = False):
        """Mensagem de andamento (ex.: espera imposta pela SEFAZ)."""
        self._status.value = message
        self._status.color = t.AMBER if warning else t.MUTED
        self._safe_update()

    def add_item(self, item_id: str, status: str, detail: str = ""):
        """Registra o resultado de um item."""
        self._counts[status] = self._counts.get(status, 0) + 1

        secondary = []
        if self._describe_id:
            name = self._describe_id(item_id)
            if name:
                secondary.append(name)
        if detail:
            secondary.append(detail)

        row = ft.Container(
            content=ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(
                                self._format_id(item_id) or "—",
                                font_family=t.DISPLAY,
                                size=t.SIZE_BODY,
                                color=t.INK,
                                selectable=True,
                            ),
                            ft.Text(
                                ". ".join(secondary),
                                size=t.SIZE_SMALL,
                                color=t.MUTED,
                                visible=bool(secondary),
                            ),
                        ],
                        spacing=1,
                        expand=True,
                    ),
                    _stamp(status),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(left=4, right=8, top=8, bottom=8),
            border=ft.border.only(bottom=ft.BorderSide(1, t.RULE)),
        )
        self._rows.controls.append(row)
        self._render_tallies()
        self._safe_update()

    def finish(self, outcome: str, message: str = ""):
        """Fecha a execução.

        Args:
            outcome: "ok", "cancelado" ou "erro".
            message: Explicação mostrada abaixo do título.
        """
        self._progress.visible = False
        if outcome == "ok":
            errors = self._counts.get("erro", 0)
            self._headline.value = "Concluído com pendências" if errors else "Concluído"
            self._headline.color = t.AMBER if errors else t.LEDGER
        elif outcome == "cancelado":
            self._headline.value = "Cancelado"
            self._headline.color = t.MUTED
        else:
            self._headline.value = "Parou com erro"
            self._headline.color = t.STAMP
        self._status.value = message
        self._status.color = t.STAMP if outcome == "erro" else t.MUTED
        self._open_folder_btn.visible = bool(self._folder and os.path.isdir(self._folder))
        self._safe_update()

    # ====== Internos ======

    def _render_tallies(self):
        self._tallies.controls.clear()
        for status, label in TALLY_ORDER:
            count = self._counts.get(status, 0)
            if not count:
                continue
            _, color = STATUS_STYLES[status]
            self._tallies.controls.append(
                ft.Row(
                    [
                        ft.Text(
                            str(count),
                            size=22,
                            font_family=t.DISPLAY,
                            weight=ft.FontWeight.W_600,
                            color=color,
                        ),
                        ft.Text(label, size=t.SIZE_SMALL, color=t.MUTED),
                    ],
                    spacing=6,
                    tight=True,  # Sem isso cada contagem ocupa a linha toda
                    vertical_alignment=ft.CrossAxisAlignment.END,
                )
            )

    def _open_folder(self, e):
        if self._folder and os.path.isdir(self._folder):
            os.startfile(self._folder)  # noqa: S606 - abre o Explorer no Windows

    def _safe_update(self):
        try:
            self.update()
        except RuntimeError:
            pass  # Ainda não está na página
