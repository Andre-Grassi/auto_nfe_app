import datetime

import flet as ft

from components.picker_row import PickerRow

DATE_FORMAT = "%d/%m/%Y"


class DateInput(PickerRow):
    """Linha clicável que abre o calendário."""

    def __init__(self, page: ft.Page, label: str, on_change=None, on_refresh=None):
        self._page = page
        super().__init__(
            label,
            pick_text="Escolher",
            button_icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
            hint="Escolha o dia",
            type_hint="dd/mm/aaaa",
            on_change=on_change,
            on_refresh=on_refresh,
        )
        # Limites entre 1980 e 2100 evitam erro de astimezone no Windows
        self._calendar = ft.DatePicker(
            on_change=self._on_date,
            first_date=datetime.datetime(1980, 1, 1),
            last_date=datetime.datetime(2100, 12, 31),
        )

    def _filled_link(self) -> str:
        return self._type_text  # Digitar uma data é rápido; não há o que limpar

    async def _pick(self) -> None:
        # A escolha chega por _on_date, quando o calendário é confirmado
        try:
            date = datetime.datetime.strptime(self._value.strip(), DATE_FORMAT)
            # Meio-dia: a conversão de fuso não muda o dia
            if 1980 <= date.year <= 2100:
                self._calendar.value = date.replace(hour=12)
        except ValueError:
            pass
        self._page.show_dialog(self._calendar)

    def _on_date(self, e):
        if e.control.value:
            self._typing = False
            self._set_by_user(e.control.value.strftime(DATE_FORMAT))
