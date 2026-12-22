from enum import Enum
from types import SimpleNamespace
from typing import List

import flet as ft

import theme as t


class FileType(Enum):
    FILE = "file"
    FOLDER = "folder"


class FileInput(ft.Row):
    def __init__(
        self,
        page: ft.Page,
        label: str,
        file_type: FileType = FileType.FILE,
        icon: str | None = None,
    ):
        """
        Componente que junta um Input de Texto com um Seletor de Arquivos nativo.
        """
        super().__init__()
        self.file_type = file_type
        self._page = page
        self.vertical_alignment = ft.CrossAxisAlignment.CENTER
        self.spacing = 10

        # Define ícone dinamicamente se não foi passado
        if icon is None:
            icon = (
                ft.Icons.DESCRIPTION
                if file_type == FileType.FILE
                else ft.Icons.FOLDER_OPEN
            )

        # 2. O Campo de Texto (Visível)
        self.text_field = t.text_field(
            label,
            expand=True,  # Ocupa o espaço disponível
            read_only=False,  # O usuário ainda pode digitar se quiser
        )

        # 3. O Botão que abre a janela
        self.pick_button = ft.IconButton(
            icon=icon,
            icon_color=t.LEDGER,
            tooltip=(
                "Escolher arquivo" if file_type == FileType.FILE else "Escolher pasta"
            ),
            on_click=self._open_picker_dialog,
        )

        # Adiciona na linha (Row)
        self.controls = [self.text_field, self.pick_button]

    async def _open_picker_dialog(self, _):
        """
        Abre a janela nativa de seleção de arquivos.
        """
        file_picker = ft.FilePicker()

        if self.file_type == FileType.FILE:
            files = await file_picker.pick_files(allow_multiple=False)
            self._on_file_picked(files)
        elif self.file_type == FileType.FOLDER:
            folder_path = await file_picker.get_directory_path()
            self._on_folder_picked(folder_path)
        else:
            raise ValueError("Tipo de arquivo desconhecido para FileInput")

    def _on_file_picked(self, files: List[ft.FilePickerFile]):
        """
        Chamado quando o usuário escolhe um arquivo na janela.
        """
        if files and len(files) > 0:
            # Pega o caminho do primeiro arquivo
            file_path = files[0].path

            if not file_path:
                return

            self._set_picked(file_path)

    def _on_folder_picked(self, folder_path: str | None):
        """
        Chamado quando o usuário escolhe uma pasta na janela.
        """
        if folder_path:
            self._set_picked(folder_path)

    def _set_picked(self, path: str):
        """Preenche o campo e avisa quem escuta on_change.

        Mudar o valor por código não dispara on_change no Flet; sem isso,
        quem guarda o valor pelo on_change (como as linhas de empresas)
        perdia o caminho escolhido no seletor.
        """
        self.text_field.value = path
        try:
            self.text_field.update()
        except RuntimeError:
            pass
        if self.text_field.on_change:
            self.text_field.on_change(SimpleNamespace(control=self.text_field, data=path))

    @property
    def value(self):
        """Atalho para pegar o valor do texto de fora"""
        return self.text_field.value

    @value.setter
    def value(self, new_value: str):
        """Atalho para settar o valor do texto de fora"""
        self.text_field.value = new_value
        try:
            self.text_field.update()
        except RuntimeError:
            # Warn
            print("FileInput: Adicione o controle à pagina antes de settar o value")
