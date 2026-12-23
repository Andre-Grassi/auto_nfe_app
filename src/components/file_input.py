import asyncio
import os
from enum import Enum

import flet as ft

import theme as t
from components.picker_row import PickerRow


class FileType(Enum):
    FILE = "file"
    FOLDER = "folder"


# Extensões aceitas em cada tipo de arquivo que o app pede
CERTIFICATE_EXTENSIONS = ["pfx", "p12"]
SHEET_EXTENSIONS = ["xlsx", "xls", "ods", "csv"]


class FileInput(PickerRow):
    """Linha clicável que abre a janela do Windows para escolher arquivo ou pasta."""

    def __init__(
        self,
        page: ft.Page,
        label: str,
        file_type: FileType = FileType.FILE,
        icon: ft.IconData | None = None,
        pick_text: str | None = None,
        hint: str = "",
        extensions: list[str] | None = None,
        compact: bool = False,
        optional: bool = False,
        on_change=None,
        on_refresh=None,
    ):
        """
        Args:
            page: Página do Flet, usada para conferir o arquivo sem travar a tela.
            file_type: Escolher um arquivo ou uma pasta.
            extensions: Extensões mostradas na janela (None = todas).
            Os demais são os de PickerRow.
        """
        self._page = page
        self.file_type = file_type
        self._extensions = extensions
        folder = file_type == FileType.FOLDER
        super().__init__(
            label,
            pick_text=pick_text or ("Escolher pasta" if folder else "Escolher arquivo"),
            icon=icon
            or (ft.Icons.FOLDER_OPEN_OUTLINED if folder else ft.Icons.DESCRIPTION_OUTLINED),
            hint=hint,
            type_text="Digitar o caminho",
            compact=compact,
            optional=optional,
            on_change=on_change,
            on_refresh=on_refresh,
        )

    def _describe(self, value: str) -> tuple[str, str]:
        parent, name = os.path.split(value.rstrip("\\/"))
        return (name, parent) if name else (value, "")

    async def _pick(self) -> str | None:
        # Abre onde está o arquivo atual, para trocar pelo vizinho
        current = self._value.strip()
        start = current if self.file_type == FileType.FOLDER else os.path.dirname(current)
        if not start or not await asyncio.to_thread(os.path.isdir, start):
            start = None

        picker = ft.FilePicker()
        if self.file_type == FileType.FOLDER:
            return await picker.get_directory_path(
                dialog_title=self._pick_text, initial_directory=start
            )
        files = await picker.pick_files(
            dialog_title=self._pick_text,
            initial_directory=start,
            file_type=(
                ft.FilePickerFileType.CUSTOM if self._extensions else ft.FilePickerFileType.ANY
            ),
            allowed_extensions=self._extensions,
            allow_multiple=False,
        )
        return files[0].path if files else None

    def _after_set(self):
        """Avisa logo se o arquivo saiu do lugar, sem esperar o download."""
        if self.file_type == FileType.FILE and self._value.strip():
            # Em outra thread: uma pasta de rede fora do ar demora a responder
            self._page.run_task(self._check_exists, self._value)

    async def _check_exists(self, path: str):
        exists = await asyncio.to_thread(os.path.isfile, path)
        if not exists and path == self._value and not self._error and not self._typing:
            self.error = "Este arquivo não está mais na pasta"
