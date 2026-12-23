"""Linha clicável: a linha inteira abre um seletor, e digitar é a exceção."""

import flet as ft

import theme as t


class PickerRow(ft.Container):
    """
    Base dos campos escolhidos num seletor (arquivo, pasta ou data).

    Clicar em qualquer ponto da linha abre o seletor. O link discreto permite
    digitar o valor à mão. Quem usa lê e escreve `value` e `error`.
    """

    def __init__(
        self,
        label: str,
        pick_text: str,
        icon: ft.IconData | None = None,
        button_icon: ft.IconData | None = None,
        hint: str = "",
        type_text: str = "Digitar",
        type_hint: str = "",
        compact: bool = False,
        optional: bool = False,
        on_change=None,
        on_refresh=None,
    ):
        """
        Args:
            label: Nome do campo.
            pick_text: Texto do botão enquanto não há valor ("Escolher planilha").
            icon: Ícone à esquerda da linha.
            button_icon: Ícone dentro do botão.
            hint: Explicação mostrada enquanto não há valor.
            type_text: Texto do link que permite digitar.
            type_hint: Exemplo dentro do campo de digitação.
            compact: Linha mais baixa, para janelas apertadas.
            optional: Vazia, a linha não pede atenção.
            on_change: Chamado com o novo valor quando o usuário o muda.
            on_refresh: Chamado sem argumentos sempre que a linha muda.
        """
        super().__init__()
        self._label = label
        self._pick_text = pick_text
        self._hint = hint
        self._type_text = type_text
        self._optional = optional
        self._value = ""
        self._error: str | None = None
        self._typing = False
        self._hovering = False
        self._picking = False
        self.on_change = on_change
        self.on_refresh = on_refresh

        one_line = dict(max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self._label_text = ft.Text(label, size=t.SIZE_SMALL, color=t.MUTED, **one_line)
        self._name_text = ft.Text(color=t.INK, weight=ft.FontWeight.W_600, **one_line)
        self._detail_text = ft.Text(size=t.SIZE_SMALL, **one_line)
        self._info = ft.Column(
            [self._label_text, self._name_text, self._detail_text], spacing=0, expand=True
        )
        self._field = t.text_field(
            label,
            hint_text=type_hint,
            expand=True,
            visible=False,
            on_change=self._on_typed,
            on_submit=self._stop_typing,
            on_blur=self._stop_typing,
        )
        self._link_text = ft.Text(size=t.SIZE_SMALL, color=t.MUTED)
        self._link = ft.TextButton(
            # O sublinhado da fonte corta as letras neste tamanho: usa a borda
            content=ft.Container(
                self._link_text, border=ft.Border(bottom=ft.BorderSide(1, t.MUTED))
            ),
            on_click=self._on_link,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=6),
                padding=ft.Padding(left=8, right=8, top=4, bottom=4),
            ),
        )
        self._button = t.KeyButton(
            pick_text, icon=button_icon, on_click=self._on_pick, compact=compact
        )
        self._icon = ft.Icon(icon, size=20 if compact else 26) if icon else None
        side = 38 if compact else 48
        self._tile = ft.Container(
            content=self._icon,
            width=side,
            height=side,
            border_radius=8,
            alignment=ft.Alignment.CENTER,
            visible=icon is not None,
        )

        self.content = ft.Row(
            [self._tile, self._info, self._field, self._link, self._button],
            spacing=12 if compact else 14,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        vertical = 8 if compact else 12
        self.padding = ft.Padding(left=12, right=14, top=vertical, bottom=vertical)
        self.border_radius = 9
        self.on_hover = self._on_row_hover
        self._render()

    # ====== O que muda em cada tipo de seletor ======

    async def _pick(self) -> str | None:
        """Abre o seletor e devolve a escolha (None se foi cancelado)."""
        raise NotImplementedError

    def _describe(self, value: str) -> tuple[str, str]:
        """Texto principal e secundário de um valor preenchido."""
        return value, ""

    def _filled_link(self) -> str:
        """Texto do link quando já há valor."""
        return "Limpar"

    def _after_set(self):
        """Gancho para conferir o valor depois que ele muda."""

    # ====== Valor e erro ======

    @property
    def value(self) -> str:
        return self._value

    @value.setter
    def value(self, new_value: str | None):
        self._value = new_value or ""
        self._error = None
        self._field.value = self._value
        self._refresh()
        self._after_set()

    @property
    def error(self) -> str | None:
        return self._error

    @error.setter
    def error(self, message: str | None):
        self._error = message
        self._refresh()

    def _set_by_user(self, value: str):
        self.value = value
        if self.on_change:
            self.on_change(value)

    # ====== Desenho ======

    def _refresh(self):
        self._render()
        try:
            self.update()
        except RuntimeError:
            pass  # Ainda não está na página
        if self.on_refresh:
            self.on_refresh()

    def _render(self):
        filled, bad = bool(self._value.strip()), bool(self._error)

        if filled:
            name, detail = self._describe(self._value)
        else:
            name, detail = self._label, self._hint
        self._label_text.visible = filled
        self._name_text.value = name
        self._name_text.size = 15 if filled else 16
        self._name_text.font_family = t.BODY if filled else t.DISPLAY
        self._detail_text.value = self._error or detail
        self._detail_text.color = t.STAMP if bad else t.MUTED
        self._detail_text.visible = bool(self._detail_text.value)

        self._info.visible = not self._typing
        self._field.visible = self._typing
        # O erro continua à vista enquanto o usuário corrige digitando
        self._field.error = self._error if self._typing else None

        self._link_text.value = self._filled_link() if filled else self._type_text
        self._link.visible = not self._typing
        needs_pick = bad or not (filled or self._optional)
        self._button.set_look(
            "Trocar" if filled and not bad else self._pick_text,
            primary=needs_pick,
        )

        accent = t.STAMP if bad else t.LEDGER
        if self._icon:
            self._icon.color = accent
        self._tile.bgcolor = t.STAMP_SOFT if bad else t.LEDGER_SOFT
        self.bgcolor = t.STAMP_WASH if bad else t.LEDGER_WASH if needs_pick else "#FFFFFF"
        strong = needs_pick or self._hovering
        self.border = ft.Border.all(1.5, accent if strong else t.RULE)
        self.tooltip = self._value if filled and not self._typing else None
        # Digitando, um clique ao lado do campo não deve abrir o seletor
        self.on_click = None if self._typing else self._on_pick
        self.ink = not self._typing

    # ====== Eventos ======

    def _on_row_hover(self, e):
        self._hovering = e.data in (True, "true")
        self._render()
        self.update()

    async def _on_pick(self, e=None):
        if self._picking:
            return  # Clique duplo: o seletor já está abrindo
        self._picking = True
        try:
            choice = await self._pick()
        finally:
            self._picking = False
        if choice:
            self._typing = False
            self._set_by_user(choice)

    async def _on_link(self, e=None):
        if self._value.strip() and self._filled_link() == "Limpar":
            self._set_by_user("")
            return
        self._typing = True
        self._refresh()
        await self._field.focus()

    def _on_typed(self, e=None):
        # Sem redesenhar: o cursor fica onde está
        self._value = self._field.value or ""
        if self.on_change:
            self.on_change(self._value)
        if self.on_refresh:
            self.on_refresh()

    def _stop_typing(self, e=None):
        if not self._typing:
            return
        self._typing = False
        # Caminho copiado do Explorer vem entre aspas
        self._set_by_user((self._field.value or "").strip().strip('"'))
