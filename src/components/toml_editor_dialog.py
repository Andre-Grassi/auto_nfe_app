"""
Componente genérico de diálogo para edição de arquivos TOML.
Suporta seções com campos key-value e tabelas com linhas editáveis.
"""

import copy
from dataclasses import dataclass, field
from typing import Any, Callable
import flet as ft

from components.file_input import FileInput, FileType
from config import credentials
from utils.dialogs import close_dialog

try:
    import tomllib
except ImportError:
    import tomli as tomllib

try:
    import tomli_w
except ImportError:
    tomli_w = None


@dataclass
class FieldConfig:
    """Configuração de um campo editável."""

    key: str
    label: str = ""
    password: bool = False
    expand: bool = False
    width: int | None = None
    file_picker: bool = False  # Adiciona botão para selecionar arquivo
    folder_picker: bool = False  # Adiciona botão para selecionar pasta
    # Se definido, o valor fica no Gerenciador de Credenciais do Windows, e
    # não no .toml. Recebe o registro (seção ou linha) e devolve a chave do
    # cofre, ou None se o registro ainda não tem como ser identificado.
    secret_key: Callable[[dict], str | None] | None = None
    # Mensagem quando secret_key devolve None mas há senha para guardar
    secret_key_missing: str = "Preencha a identificação para guardar a senha"
    # Confere o valor antes de salvar: devolve a mensagem de erro ou None
    validate: Callable[[str], str | None] | None = None


@dataclass
class SectionConfig:
    """Configuração de uma seção TOML com campos key-value."""

    key: str
    label: str
    fields: list[FieldConfig] = field(default_factory=list)


@dataclass
class TableConfig:
    """Configuração de uma tabela TOML (array de objetos)."""

    key: str
    label: str
    columns: list[FieldConfig] = field(default_factory=list)
    checkbox: bool = False  # Exibe checkbox para seleção de linhas
    checkbox_field: str = "selecionada"  # Campo para armazenar estado do checkbox
    columns_per_row: int | None = None  # Colunas por linha (None = todas em uma linha)


class TomlEditorDialog:
    """
    Diálogo genérico para editar arquivos TOML.

    Suporta:
    - Seções com campos de texto (SectionConfig)
    - Tabelas com linhas editáveis (TableConfig)
    """

    def __init__(
        self,
        page: ft.Page,
        file_path: str,
        title: str = "Editar Configurações",
        config: list[SectionConfig | TableConfig] | None = None,
        on_saved=None,
    ):
        """
        Args:
            page: Página do Flet para exibir o diálogo.
            file_path: Caminho para o arquivo TOML.
            title: Título do diálogo.
            config: Lista de SectionConfig/TableConfig para renderizar.
            on_saved: Função chamada sem argumentos depois de salvar com sucesso.
        """
        self._on_saved = on_saved
        self._page = page
        self._file_path = file_path
        self._config = config or []
        self._data: dict[str, Any] = {}
        self._field_refs: dict[str, ft.TextField] = {}  # Referências para campos de seção
        self._table_lists: dict[str, ft.Column] = {}  # Referências para listas de tabela

        # Container principal do conteúdo
        self._content = ft.Column(
            spacing=20,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

        # Dialog
        self._dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title, size=18, weight=ft.FontWeight.W_500),
            content=ft.Container(
                content=self._content,
                width=650,
                height=450,
            ),
            actions=[
                ft.Row(
                    [
                        ft.Container(expand=True),
                        ft.TextButton("Cancelar", on_click=self._close),
                        ft.TextButton("Salvar", on_click=self._save),
                    ],
                    expand=True,
                ),
            ],
        )

    @property
    def dialog(self) -> ft.AlertDialog:
        """Retorna o AlertDialog."""
        return self._dialog

    def open(self, e=None):
        """Abre o diálogo e carrega dados do TOML."""
        self._load_data()
        self._build_content()
        self._page.show_dialog(self._dialog)

    def get_data(self) -> dict[str, Any]:
        """Retorna os dados atuais do TOML."""
        self._load_data()
        return self._data

    def _load_data(self):
        """Carrega dados do arquivo TOML e as senhas do cofre do Windows."""
        try:
            with open(self._file_path, "rb") as f:
                self._data = tomllib.load(f)
        except FileNotFoundError:
            self._data = {}
        except Exception as ex:
            print(f"Erro ao ler {self._file_path}: {ex}")
            self._data = {}

        # Senhas ficam no cofre; o .toml só tem o resto. Guarda as chaves
        # carregadas para apagar do cofre o que for removido ao salvar.
        self._loaded_secret_keys: set[str] = set()
        for record, field_cfg in self._secret_fields():
            key = field_cfg.secret_key(record)
            secret = credentials.get_secret(key)
            if key and secret:
                self._loaded_secret_keys.add(key)
                record[field_cfg.key] = secret

    def _validate(self) -> str | None:
        """Primeiro erro dos campos com validate, já dizendo onde está."""
        for cfg in self._config:
            if isinstance(cfg, SectionConfig):
                record = self._data.get(cfg.key, {})
                for field_cfg in cfg.fields:
                    if field_cfg.validate:
                        erro = field_cfg.validate(str(record.get(field_cfg.key, "") or ""))
                        if erro:
                            return f"{field_cfg.label or field_cfg.key}: {erro}"
            elif isinstance(cfg, TableConfig):
                rows = self._data.get(cfg.key, [])
                for i, record in enumerate(rows if isinstance(rows, list) else [], 1):
                    for field_cfg in cfg.columns:
                        if field_cfg.validate:
                            erro = field_cfg.validate(str(record.get(field_cfg.key, "") or ""))
                            if erro:
                                nome = record.get("nome") or f"Linha {i}"
                                return f"{nome}: {erro}"
        return None

    def _secret_fields(self):
        """Pares (registro, campo) de todos os campos guardados no cofre."""
        for cfg in self._config:
            if isinstance(cfg, SectionConfig):
                record = self._data.setdefault(cfg.key, {})
                for field_cfg in cfg.fields:
                    if field_cfg.secret_key:
                        yield record, field_cfg
            elif isinstance(cfg, TableConfig):
                rows = self._data.get(cfg.key, [])
                if not isinstance(rows, list):
                    continue
                for record in rows:
                    for field_cfg in cfg.columns:
                        if field_cfg.secret_key:
                            yield record, field_cfg

    def _store_secrets(self) -> str | None:
        """Move as senhas para o cofre e as tira do .toml.

        Returns:
            Mensagem de erro se alguma senha não puder ser guardada.
        """
        pending = []
        for record, field_cfg in self._secret_fields():
            value = str(record.get(field_cfg.key, "") or "")
            key = field_cfg.secret_key(record)
            if value and not key:
                return field_cfg.secret_key_missing
            pending.append((record, field_cfg, key, value))

        kept_keys = set()
        for record, field_cfg, key, value in pending:
            if not key:
                continue
            if value and not credentials.set_secret(key, value):
                # Cofre indisponível: mantém no arquivo para não perder a senha
                continue
            if value:
                kept_keys.add(key)
            record[field_cfg.key] = ""

        # Empresas removidas ou com CNPJ alterado: a senha antiga é apagada
        # do cofre só depois que o arquivo for gravado (ver _save)
        self._stale_secret_keys = self._loaded_secret_keys - kept_keys
        self._loaded_secret_keys = kept_keys
        return None

    def _save(self, e):
        """Salva dados no arquivo TOML."""
        if tomli_w is None:
            print("Erro: tomli_w não instalado. Execute: pip install tomli-w")
            close_dialog(self._dialog)
            return

        # Atualiza dados das seções
        for cfg in self._config:
            if isinstance(cfg, SectionConfig):
                if cfg.key not in self._data:
                    self._data[cfg.key] = {}
                for field_cfg in cfg.fields:
                    ref_key = f"{cfg.key}.{field_cfg.key}"
                    if ref_key in self._field_refs:
                        self._data[cfg.key][field_cfg.key] = self._field_refs[ref_key].value

        error = self._validate()
        if error:
            self._page.show_dialog(ft.SnackBar(ft.Text(error)))
            return

        snapshot = copy.deepcopy(self._data)
        error = self._store_secrets()
        if error:
            self._data = snapshot
            self._page.show_dialog(ft.SnackBar(ft.Text(error)))
            return

        try:
            with open(self._file_path, "wb") as f:
                tomli_w.dump(self._data, f)
            print(f"Dados salvos em: {self._file_path}")
            for old_key in self._stale_secret_keys:
                credentials.delete_secret(old_key)
        except Exception as ex:
            # Volta as senhas para a memória: o diálogo continua aberto
            self._data = snapshot
            # Mantém o diálogo aberto para o usuário não perder o que digitou
            self._page.show_dialog(
                ft.SnackBar(ft.Text(f"Não foi possível salvar: {ex}"))
            )
            return

        close_dialog(self._dialog)
        if self._on_saved:
            self._on_saved()

    def _close(self, e):
        """Fecha o diálogo sem salvar."""
        close_dialog(self._dialog)

    def _build_content(self):
        """Constrói o conteúdo do diálogo baseado na configuração."""
        self._content.controls.clear()
        self._field_refs.clear()
        self._table_lists.clear()

        for cfg in self._config:
            if isinstance(cfg, SectionConfig):
                self._content.controls.append(self._build_section(cfg))
            elif isinstance(cfg, TableConfig):
                self._content.controls.append(self._build_table(cfg))

    def _build_section(self, cfg: SectionConfig) -> ft.Control:
        """Constrói uma seção com campos key-value."""
        section_data = self._data.get(cfg.key, {})

        fields_column = ft.Column(spacing=10)

        for field_cfg in cfg.fields:
            ref_key = f"{cfg.key}.{field_cfg.key}"

            # Se tem file_picker ou folder_picker, usa FileInput
            if field_cfg.file_picker or field_cfg.folder_picker:
                file_type = FileType.FOLDER if field_cfg.folder_picker else FileType.FILE
                file_input = FileInput(
                    page=self._page,
                    label=field_cfg.label or field_cfg.key,
                    file_type=file_type,
                )
                fields_column.controls.append(file_input)
                file_input.value = str(section_data.get(field_cfg.key, ""))
                self._field_refs[ref_key] = file_input.text_field
            else:
                text_field = ft.TextField(
                    label=field_cfg.label or field_cfg.key,
                    value=str(section_data.get(field_cfg.key, "")),
                    password=field_cfg.password,
                    can_reveal_password=field_cfg.password,
                    expand=field_cfg.expand,
                    width=field_cfg.width,
                )
                self._field_refs[ref_key] = text_field
                fields_column.controls.append(text_field)

        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(cfg.label, size=16, weight=ft.FontWeight.W_500),
                    fields_column,
                ],
                spacing=10,
            ),
            padding=10,
            border=ft.border.all(1, ft.Colors.OUTLINE),
            border_radius=8,
        )

    def _build_table(self, cfg: TableConfig) -> ft.Control:
        """Constrói uma tabela com linhas editáveis."""
        table_data = self._data.get(cfg.key, [])
        if not isinstance(table_data, list):
            table_data = []
            self._data[cfg.key] = table_data

        # Lista de linhas
        list_column = ft.Column(
            spacing=2,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        self._table_lists[cfg.key] = list_column

        # Popula linhas
        self._refresh_table(cfg)

        # Botão adicionar
        btn_add = ft.TextButton(
            content=ft.Text("+ Adicionar"),
            on_click=lambda e, c=cfg: self._add_table_row(c),
        )

        return ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(cfg.label, size=16, weight=ft.FontWeight.W_500),
                            ft.Container(expand=True),
                            btn_add,
                        ],
                    ),
                    list_column,
                ],
                spacing=10,
                expand=True,
            ),
            padding=10,
            border=ft.border.all(1, ft.Colors.OUTLINE),
            border_radius=8,
            expand=True,
        )

    def _refresh_table(self, cfg: TableConfig):
        """Recria as linhas da tabela."""
        list_column = self._table_lists.get(cfg.key)
        if not list_column:
            return

        list_column.controls.clear()
        table_data = self._data.get(cfg.key, [])

        for i, row_data in enumerate(table_data):
            # Adiciona divisor entre entradas (não antes da primeira)
            if i > 0:
                divider = ft.Row(
                    [
                        ft.Container(
                            content=ft.Divider(height=1, color=ft.Colors.OUTLINE_VARIANT),
                            width=None,
                            expand=True,
                        )
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                )
                # Container para centralizar o divisor com 50% da largura
                divider_container = ft.Container(
                    content=divider,
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding(left=100, right=100, top=15, bottom=15),
                )
                list_column.controls.append(divider_container)
            
            row = self._create_table_row(cfg, i, row_data)
            list_column.controls.append(row)

        try:
            list_column.update()
        except RuntimeError:
            pass

    def _create_table_row(self, cfg: TableConfig, index: int, row_data: dict) -> ft.Control:
        """Cria uma linha da tabela (pode ter múltiplas linhas visuais)."""
        
        # Se columns_per_row está definido, divide em múltiplas linhas
        if cfg.columns_per_row and len(cfg.columns) > cfg.columns_per_row:
            return self._create_multirow_table_entry(cfg, index, row_data)
        
        # Layout padrão: tudo em uma linha
        controls = []

        # Checkbox (se configurado)
        if cfg.checkbox:
            checkbox = ft.Checkbox(
                value=row_data.get(cfg.checkbox_field, False),
                on_change=lambda e, idx=index, c=cfg: self._update_table_field(
                    c.key, idx, c.checkbox_field, e.control.value
                ),
            )
            controls.append(checkbox)

        # Campos
        for field_cfg in cfg.columns:
            # Se tem file_picker ou folder_picker, usa FileInput
            if field_cfg.file_picker or field_cfg.folder_picker:
                file_type = FileType.FOLDER if field_cfg.folder_picker else FileType.FILE
                file_input = FileInput(
                    page=self._page,
                    label=field_cfg.label or field_cfg.key,
                    file_type=file_type,
                )
                file_input.value = str(row_data.get(field_cfg.key, ""))
                # Registra callback de mudança no text_field interno
                file_input.text_field.on_change = (
                    lambda e, idx=index, c=cfg, f=field_cfg: self._update_table_field(
                        c.key, idx, f.key, e.control.value
                    )
                )
                if field_cfg.expand:
                    file_input.expand = True
                elif field_cfg.width:
                    file_input.width = field_cfg.width
                controls.append(file_input)
            else:
                text_field = ft.TextField(
                    value=str(row_data.get(field_cfg.key, "")),
                    label=field_cfg.label,
                    expand=field_cfg.expand,
                    width=field_cfg.width,
                    border_color=ft.Colors.OUTLINE_VARIANT,
                    password=field_cfg.password,
                    can_reveal_password=field_cfg.password,
                    on_change=lambda e, idx=index, c=cfg, f=field_cfg: self._update_table_field(
                        c.key, idx, f.key, e.control.value
                    ),
                )
                controls.append(text_field)

        # Botão deletar
        delete_btn = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_color=ft.Colors.RED_400,
            tooltip="Remover",
            on_click=lambda e, idx=index, c=cfg: self._remove_table_row(c, idx),
        )
        controls.append(delete_btn)

        return ft.Container(
            content=ft.Row(
                controls,
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            border_radius=8,
            padding=ft.Padding(left=10, right=10, top=5, bottom=5),
        )

    def _create_multirow_table_entry(self, cfg: TableConfig, index: int, row_data: dict) -> ft.Control:
        """Cria uma entrada de tabela com múltiplas linhas visuais."""
        rows = []
        cols_per_row = cfg.columns_per_row or 3
        
        # Primeira linha: checkbox + primeiras colunas + botão delete
        first_row_controls = []
        
        if cfg.checkbox:
            checkbox = ft.Checkbox(
                value=row_data.get(cfg.checkbox_field, False),
                on_change=lambda e, idx=index, c=cfg: self._update_table_field(
                    c.key, idx, c.checkbox_field, e.control.value
                ),
            )
            first_row_controls.append(checkbox)
        
        # Divide colunas em chunks
        column_chunks = [
            cfg.columns[i:i + cols_per_row]
            for i in range(0, len(cfg.columns), cols_per_row)
        ]
        
        # Primeira chunk na primeira linha
        for field_cfg in column_chunks[0]:
            # Se tem file_picker ou folder_picker, usa FileInput
            if field_cfg.file_picker or field_cfg.folder_picker:
                file_type = FileType.FOLDER if field_cfg.folder_picker else FileType.FILE
                file_input = FileInput(
                    page=self._page,
                    label=field_cfg.label or field_cfg.key,
                    file_type=file_type,
                )
                file_input.value = str(row_data.get(field_cfg.key, ""))
                file_input.text_field.on_change = (
                    lambda e, idx=index, c=cfg, f=field_cfg: self._update_table_field(
                        c.key, idx, f.key, e.control.value
                    )
                )
                file_input.expand = True
                first_row_controls.append(file_input)
            else:
                text_field = ft.TextField(
                    value=str(row_data.get(field_cfg.key, "")),
                    label=field_cfg.label,
                    expand=True,
                    border_color=ft.Colors.OUTLINE_VARIANT,
                    password=field_cfg.password,
                    can_reveal_password=field_cfg.password,
                    on_change=lambda e, idx=index, c=cfg, f=field_cfg: self._update_table_field(
                        c.key, idx, f.key, e.control.value
                    ),
                )
                first_row_controls.append(text_field)
        
        # Botão delete na primeira linha
        delete_btn = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_color=ft.Colors.RED_400,
            tooltip="Remover",
            on_click=lambda e, idx=index, c=cfg: self._remove_table_row(c, idx),
        )
        first_row_controls.append(delete_btn)
        
        rows.append(
            ft.Row(
                first_row_controls,
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
        
        # Linhas adicionais para o resto das colunas
        for chunk in column_chunks[1:]:
            row_controls = []
            # Espaço para alinhar com checkbox
            if cfg.checkbox:
                row_controls.append(ft.Container(width=40))
            
            for field_cfg in chunk:
                # Se tem file_picker ou folder_picker, usa FileInput
                if field_cfg.file_picker or field_cfg.folder_picker:
                    file_type = FileType.FOLDER if field_cfg.folder_picker else FileType.FILE
                    file_input = FileInput(
                        page=self._page,
                        label=field_cfg.label or field_cfg.key,
                        file_type=file_type,
                    )
                    file_input.value = str(row_data.get(field_cfg.key, ""))
                    file_input.text_field.on_change = (
                        lambda e, idx=index, c=cfg, f=field_cfg: self._update_table_field(
                            c.key, idx, f.key, e.control.value
                        )
                    )
                    file_input.expand = True
                    row_controls.append(file_input)
                else:
                    text_field = ft.TextField(
                        value=str(row_data.get(field_cfg.key, "")),
                        label=field_cfg.label,
                        expand=True,
                        border_color=ft.Colors.OUTLINE_VARIANT,
                        password=field_cfg.password,
                        can_reveal_password=field_cfg.password,
                        on_change=lambda e, idx=index, c=cfg, f=field_cfg: self._update_table_field(
                            c.key, idx, f.key, e.control.value
                        ),
                    )
                    row_controls.append(text_field)
            
            # Espaço para alinhar com botão delete
            row_controls.append(ft.Container(width=40))
            
            rows.append(
                ft.Row(
                    row_controls,
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
        
        return ft.Container(
            content=ft.Column(rows, spacing=15),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            border_radius=8,
            padding=ft.Padding(left=10, right=10, top=8, bottom=8),
        )

    def _update_table_field(self, table_key: str, index: int, field: str, value: Any):
        """Atualiza um campo de uma linha da tabela."""
        table_data = self._data.get(table_key, [])
        if 0 <= index < len(table_data):
            table_data[index][field] = value

    def _add_table_row(self, cfg: TableConfig):
        """Adiciona nova linha à tabela."""
        table_data = self._data.get(cfg.key, [])
        if not isinstance(table_data, list):
            table_data = []
            self._data[cfg.key] = table_data

        new_row = {}
        if cfg.checkbox:
            new_row[cfg.checkbox_field] = True
        for field_cfg in cfg.columns:
            new_row[field_cfg.key] = ""

        table_data.append(new_row)
        self._refresh_table(cfg)

    def _remove_table_row(self, cfg: TableConfig, index: int):
        """Remove uma linha da tabela."""
        table_data = self._data.get(cfg.key, [])
        if 0 <= index < len(table_data):
            table_data.pop(index)
            self._refresh_table(cfg)
