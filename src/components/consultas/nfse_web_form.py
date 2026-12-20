import datetime
import os

import flet as ft

try:
    import tomllib
except ImportError:
    import tomli as tomllib

import theme as t
from components.empresas_editor_dialog import EmpresasEditorDialog
from components.file_input import FileInput, FileType
from components.run_ledger import format_cnpj
from components.toml_editor_dialog import (
    TomlEditorDialog,
    SectionConfig,
    FieldConfig,
)
from config import credentials
from config.paths import PROFILE_PATH, EMPRESAS_NFSE_PATH

DATE_FORMAT = "%d/%m/%Y"

# Valores do modelo criado na primeira execução: não preenchem o formulário
_PLACEHOLDERS = {"SEU_USUARIO_NFSE", "SUA_SENHA_NFSE"}


def previous_month(today: datetime.date) -> tuple[datetime.date, datetime.date]:
    """Primeiro e último dia do mês anterior (o período usual de fechamento)."""
    last = today.replace(day=1) - datetime.timedelta(days=1)
    return last.replace(day=1), last


def current_month(today: datetime.date) -> tuple[datetime.date, datetime.date]:
    """Primeiro dia do mês atual até hoje."""
    return today.replace(day=1), today


class NfseWebForm(ft.Column):
    """Formulário da consulta de NFS-e pelo portal e-Nota (Betha)."""

    def __init__(self, page: ft.Page):
        """
        Args:
            page: Página do Flet, usada pelos seletores de arquivo e diálogos.
        """
        super().__init__(spacing=24)
        self._page = page

        # ====== Acesso ao e-Nota ======
        self.profile_editor = TomlEditorDialog(
            page=self._page,
            file_path=PROFILE_PATH,
            title="Acesso salvo do e-Nota",
            config=[
                SectionConfig(
                    key="nfse",
                    label="Acesso ao e-Nota",
                    fields=[
                        FieldConfig(key="usuario", label="Usuário"),
                        FieldConfig(
                            key="senha",
                            label="Senha",
                            password=True,
                            # Guardada no Gerenciador de Credenciais do Windows
                            secret_key=lambda _: credentials.ENOTA_KEY,
                        ),
                        FieldConfig(
                            key="pasta_relatorio",
                            label="Pasta para salvar",
                            folder_picker=True,
                        ),
                    ],
                ),
            ],
            on_saved=self._load_profile,
        )
        self.usuario_input = t.text_field("Usuário do e-Nota", expand=True)
        self.senha_input = t.text_field(
            "Senha", password=True, can_reveal_password=True, expand=True
        )

        # ====== Período ======
        self.data_inicial_input = t.text_field("De", hint_text="dd/mm/aaaa", expand=True)
        self.data_final_input = t.text_field("Até", hint_text="dd/mm/aaaa", expand=True)
        self.date_picker_inicial = self._date_picker(self.data_inicial_input)
        self.date_picker_final = self._date_picker(self.data_final_input)
        self._period_buttons = {
            "anterior": self._period_chip("Mês passado", previous_month),
            "atual": self._period_chip("Este mês", current_month),
        }

        # ====== Empresas ======
        self.empresas_editor = EmpresasEditorDialog(
            page=self._page,
            file_path=EMPRESAS_NFSE_PATH,
            title="Empresas no e-Nota",
            on_saved=self._render_companies,
        )
        self._companies_list = ft.Column(spacing=0)
        self._companies_count = ft.Text("", size=t.SIZE_SMALL, color=t.MUTED)

        # ====== O que baixar ======
        self.check_relatorio = ft.Checkbox(
            label="Relatório de notas (PDF)", value=True, active_color=t.LEDGER
        )
        self.check_nota = ft.Checkbox(
            label="Notas em XML", value=False, active_color=t.LEDGER
        )
        self.download_folder_input = FileInput(
            self._page,
            label="Salvar em",
            icon=ft.Icons.FOLDER_OPEN_OUTLINED,
            file_type=FileType.FOLDER,
        )

        self.controls = [
            self._group(
                "Acesso ao e-Nota",
                ft.Row([self.usuario_input, self.senha_input], spacing=16),
                action=t.quiet_button(
                    "Editar acesso salvo",
                    icon=ft.Icons.EDIT_OUTLINED,
                    on_click=self.profile_editor.open,
                ),
            ),
            self._group(
                "Período",
                ft.Column(
                    [
                        ft.Row(list(self._period_buttons.values()), spacing=8),
                        ft.Row(
                            [
                                self._date_row(self.data_inicial_input, self.date_picker_inicial),
                                self._date_row(self.data_final_input, self.date_picker_final),
                            ],
                            spacing=16,
                        ),
                    ],
                    spacing=12,
                ),
            ),
            self._group(
                "Empresas",
                ft.Column([self._companies_count, self._companies_list], spacing=6),
                action=ft.Row(
                    [
                        t.quiet_button("Marcar todas", on_click=lambda e: self._select_all(True)),
                        t.quiet_button("Limpar", on_click=lambda e: self._select_all(False)),
                        t.quiet_button(
                            "Editar lista",
                            icon=ft.Icons.EDIT_OUTLINED,
                            on_click=self.empresas_editor.open,
                        ),
                    ],
                    spacing=0,
                ),
            ),
            self._group(
                "O que baixar",
                ft.Column(
                    [
                        ft.Row([self.check_relatorio, self.check_nota], spacing=24),
                        self.download_folder_input,
                    ],
                    spacing=8,
                ),
            ),
        ]

        # Preenche o que dá para preencher sozinho
        self._load_profile()
        self._apply_period(previous_month)
        self._render_companies()

    # ====== Blocos de layout ======

    @staticmethod
    def _group(title: str, body: ft.Control, action: ft.Control | None = None) -> ft.Column:
        header = ft.Row(
            [t.section(title)] + ([action] if action else []),
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Column([header, body], spacing=10)

    def _date_picker(self, field: ft.TextField) -> ft.DatePicker:
        def on_change(e):
            if e.control.value:
                field.value = e.control.value.strftime(DATE_FORMAT)
                field.update()
                self._highlight_period(None)

        # Limites entre 1980 e 2100 evitam erro de astimezone no Windows
        return ft.DatePicker(
            on_change=on_change,
            first_date=datetime.datetime(1980, 1, 1),
            last_date=datetime.datetime(2100, 12, 31),
        )

    def _date_row(self, field: ft.TextField, picker: ft.DatePicker) -> ft.Row:
        return ft.Row(
            [
                field,
                ft.IconButton(
                    icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
                    icon_color=t.LEDGER,
                    tooltip="Escolher no calendário",
                    on_click=lambda _: self._page.show_dialog(picker),
                ),
            ],
            expand=True,
            spacing=4,
        )

    def _period_chip(self, label: str, period_fn) -> ft.OutlinedButton:
        return ft.OutlinedButton(
            content=ft.Text(label),
            on_click=lambda e: self._apply_period(period_fn),
            data=period_fn,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
        )

    # ====== Período ======

    def _apply_period(self, period_fn):
        start, end = period_fn(datetime.date.today())
        self.data_inicial_input.value = start.strftime(DATE_FORMAT)
        self.data_final_input.value = end.strftime(DATE_FORMAT)
        self._highlight_period(period_fn)
        self._safe_update(self.data_inicial_input, self.data_final_input)

    def _highlight_period(self, period_fn):
        """Destaca o atalho de período em uso (nenhum se a data foi digitada)."""
        for btn in self._period_buttons.values():
            active = btn.data is period_fn
            btn.style = ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=6),
                bgcolor=t.LEDGER_SOFT if active else None,
                side=ft.BorderSide(1, t.LEDGER if active else t.RULE),
                color=t.LEDGER if active else t.INK,
            )
            self._safe_update(btn)

    # ====== Empresas ======

    def company_names(self) -> dict[str, str]:
        """CNPJ (só dígitos) -> nome, para mostrar no registro da execução."""
        names = {}
        for emp in self.empresas_editor.get_empresas():
            digits = "".join(ch for ch in str(emp.get("cnpj_cpf", "")) if ch.isdigit())
            names[digits] = emp.get("nome", "")
        return names

    def _render_companies(self):
        empresas = self.empresas_editor.get_empresas()
        self._companies_list.controls.clear()

        if not empresas:
            self._companies_count.value = "Nenhuma empresa ainda. Use Editar lista para adicionar."
        for i, emp in enumerate(empresas):
            self._companies_list.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Checkbox(
                                value=bool(emp.get("selecionada", False)),
                                active_color=t.LEDGER,
                                on_change=lambda e, idx=i: self._toggle_company(
                                    idx, e.control.value
                                ),
                            ),
                            ft.Text(
                                emp.get("nome") or "Sem nome",
                                size=t.SIZE_BODY,
                                color=t.INK,
                                expand=True,
                            ),
                            ft.Text(
                                format_cnpj(str(emp.get("cnpj_cpf", ""))),
                                font_family=t.DISPLAY,
                                size=t.SIZE_BODY,
                                color=t.MUTED,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=ft.Padding(left=0, right=8, top=0, bottom=0),
                    border=ft.border.only(bottom=ft.BorderSide(1, t.RULE)),
                )
            )
        self._update_companies_count()
        self._safe_update(self._companies_list)

    def _toggle_company(self, index: int, selected: bool):
        self.empresas_editor.set_selected(index, selected)
        self._update_companies_count()

    def _select_all(self, selected: bool):
        for i, _ in enumerate(self.empresas_editor.get_empresas()):
            self.empresas_editor.set_selected(i, selected)
        self._render_companies()

    def _update_companies_count(self):
        total = len(self.empresas_editor.get_empresas())
        if total:
            marked = len(self.empresas_editor.get_selected_cnpj_cpf())
            self._companies_count.value = f"{marked} de {total} marcadas para baixar"
        self._safe_update(self._companies_count)

    # ====== Acesso salvo ======

    def _load_profile(self):
        """Preenche usuário, senha e pasta com o acesso salvo em profile.toml."""
        try:
            with open(PROFILE_PATH, "rb") as f:
                nfse_data = tomllib.load(f).get("nfse", {})
        except (FileNotFoundError, tomllib.TOMLDecodeError):
            return

        def real(value: str) -> str:
            value = str(value or "")
            # Ignora os valores de exemplo e caminhos de exemplo do modelo
            if value in _PLACEHOLDERS or value.startswith("C:\\caminho"):
                return ""
            return value

        self.usuario_input.value = real(nfse_data.get("usuario"))
        # Senha vem do cofre do Windows (o .toml antigo pode ainda ter uma)
        self.senha_input.value = credentials.get_secret(credentials.ENOTA_KEY) or real(
            nfse_data.get("senha")
        )
        folder = real(nfse_data.get("pasta_relatorio"))
        if folder:
            self.download_folder_input.value = folder
        self._safe_update(self)

    # ====== Validação ======

    def validate_inputs(self) -> tuple[bool, str | None]:
        """
        Valida o formulário.

        Returns:
            (True, None) se válido; (False, mensagem) caso contrário.
            Cada campo inválido mostra o próprio erro.
        """
        errors = []

        def check(field: ft.TextField, message: str | None):
            field.error = message
            self._safe_update(field)
            if message:
                errors.append(message)

        check(self.usuario_input, None if (self.usuario_input.value or "").strip() else "Informe o usuário")
        check(self.senha_input, None if (self.senha_input.value or "").strip() else "Informe a senha")

        dates = {}
        for key, field in (("ini", self.data_inicial_input), ("fim", self.data_final_input)):
            try:
                dates[key] = datetime.datetime.strptime((field.value or "").strip(), DATE_FORMAT)
                check(field, None)
            except ValueError:
                check(field, "Use dd/mm/aaaa")
        if len(dates) == 2 and dates["fim"] < dates["ini"]:
            check(self.data_final_input, "Termina antes do início")

        folder = (self.download_folder_input.value or "").strip()
        check(
            self.download_folder_input.text_field,
            None if folder else "Escolha onde salvar",
        )

        if not self.empresas_editor.get_selected_cnpj_cpf():
            errors.append("Marque ao menos uma empresa")
        if not self.check_relatorio.value and not self.check_nota.value:
            errors.append("Escolha relatório, XML ou os dois")

        if errors:
            return (False, errors[0] if len(errors) == 1 else "Corrija os campos destacados")
        return (True, None)

    def get_values(self):
        """Valores do formulário, já limpos. Empresas vêm das marcadas na lista."""
        return {
            "usuario": (self.usuario_input.value or "").strip(),
            "senha": self.senha_input.value,
            "cnpjs": self.empresas_editor.get_selected_cnpj_cpf(),
            "data_inicial": (self.data_inicial_input.value or "").strip(),
            "data_final": (self.data_final_input.value or "").strip(),
            "download_path": os.path.normpath(
                (self.download_folder_input.value or "").strip()
            ),
            "check_relatorio": self.check_relatorio.value,
            "check_nota": self.check_nota.value,
        }

    @staticmethod
    def _safe_update(*controls: ft.Control):
        for c in controls:
            try:
                c.update()
            except RuntimeError:
                pass  # Ainda não está na página
