import os
import re

import flet as ft

try:
    import tomllib
except ImportError:
    import tomli as tomllib

import theme as t
from components.file_input import FileInput, FileType
from components.toml_editor_dialog import (
    TomlEditorDialog,
    TableConfig,
    FieldConfig,
)
from config import credentials
from config.paths import EMPRESAS_NFE_PATH

# CNPJ do modelo criado na primeira execução: não é uma empresa de verdade
_PLACEHOLDER_CNPJ = "00000000000000"


class PlanilhaForm(ft.Column):
    """Formulário da consulta de NF-e por planilha de chaves de acesso."""

    def __init__(self, page: ft.Page):
        """
        Args:
            page: Página do Flet, usada pelos seletores de arquivo e diálogos.
        """
        super().__init__(spacing=16)
        self._page = page
        self._profiles: list[dict] = []

        # Editor das empresas (empresas_nfe.toml)
        self.profile_editor = TomlEditorDialog(
            page=self._page,
            file_path=EMPRESAS_NFE_PATH,
            title="Empresas para NF-e",
            config=[
                TableConfig(
                    key="empresas",
                    label="Empresas",
                    columns_per_row=3,  # Divide em 2 linhas visuais
                    columns=[
                        FieldConfig(key="nome", label="Nome", expand=True),
                        FieldConfig(key="cnpj_cpf", label="CNPJ/CPF", width=150),
                        FieldConfig(key="caminho_certificado", label="Certificado", file_picker=True),
                        FieldConfig(
                            key="senha",
                            label="Senha do certificado",
                            password=True,
                            width=120,
                            # Guardada no Gerenciador de Credenciais do Windows
                            secret_key=lambda row: credentials.certificate_key(
                                row.get("cnpj_cpf", "")
                            ),
                            secret_key_missing=(
                                "Preencha o CNPJ/CPF da empresa para guardar "
                                "a senha do certificado"
                            ),
                        ),
                        FieldConfig(key="caminho_relacao", label="Planilha", file_picker=True),
                        FieldConfig(key="pasta_xml", label="Pasta dos XMLs", folder_picker=True),
                    ],
                ),
            ],
            on_saved=self._reload_profiles,
        )

        # --- Empresa ---
        self.company_dropdown = ft.Dropdown(
            label="Empresa",
            hint_text="Escolha uma empresa salva",
            filled=True,
            fill_color=t.SHEET,
            border_color=t.RULE,
            text_size=t.SIZE_BODY,
            expand=True,
            on_select=self._on_company_selected,
        )
        btn_edit_profiles = t.quiet_button(
            "Editar empresas", icon=ft.Icons.EDIT_OUTLINED, on_click=self.profile_editor.open
        )

        # --- Campos ---
        self.cnpj_cpf_input = t.text_field("CNPJ ou CPF do destinatário", expand=True)
        self.password_input = t.text_field(
            "Senha do certificado", password=True, can_reveal_password=True, expand=True
        )
        self.cert_input = FileInput(
            self._page, label="Certificado A1 (.pfx)", icon=ft.Icons.BADGE_OUTLINED
        )
        self.sheet_input = FileInput(
            self._page,
            label="Planilha com as chaves de acesso",
            icon=ft.Icons.TABLE_CHART_OUTLINED,
        )
        self.folder_input = FileInput(
            self._page,
            label="Salvar XMLs em",
            icon=ft.Icons.FOLDER_OPEN_OUTLINED,
            file_type=FileType.FOLDER,
        )

        self.controls = [
            ft.Row(
                [self.company_dropdown, btn_edit_profiles],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row([self.cnpj_cpf_input, self.password_input], spacing=16),
            self.cert_input,
            self.sheet_input,
            self.folder_input,
        ]

        self._reload_profiles(auto_select=True)

    # ====== Empresas ======

    def _get_profiles(self) -> list[dict]:
        """Carrega lista de empresas do arquivo TOML, sem o modelo de exemplo."""
        try:
            with open(EMPRESAS_NFE_PATH, "rb") as f:
                data = tomllib.load(f)
        except Exception:
            return []
        return [
            p
            for p in data.get("empresas", [])
            if self._clean_cnpj_cpf(str(p.get("cnpj_cpf", ""))) != _PLACEHOLDER_CNPJ
        ]

    def _reload_profiles(self, auto_select: bool = False):
        """Atualiza as opções do seletor depois de editar as empresas."""
        self._profiles = self._get_profiles()
        self.company_dropdown.options = [
            ft.DropdownOption(key=str(i), text=p.get("nome") or p.get("cnpj_cpf", ""))
            for i, p in enumerate(self._profiles)
        ]
        self.company_dropdown.hint_text = (
            "Escolha uma empresa salva"
            if self._profiles
            else "Nenhuma empresa salva: use Editar empresas"
        )
        if auto_select and len(self._profiles) == 1:
            # Uma só empresa: já preenche tudo
            self.company_dropdown.value = "0"
            self._fill_from_profile(self._profiles[0])
        try:
            self.company_dropdown.update()
        except RuntimeError:
            pass

    def _on_company_selected(self, e):
        if e.control.value is None:
            return
        index = int(e.control.value)
        if 0 <= index < len(self._profiles):
            self._fill_from_profile(self._profiles[index])

    def _fill_from_profile(self, profile: dict):
        """Preenche os campos com os dados da empresa."""
        self.cnpj_cpf_input.value = profile.get("cnpj_cpf", "")
        # Senha vem do cofre do Windows (o .toml antigo pode ainda ter uma)
        self.password_input.value = credentials.get_secret(
            credentials.certificate_key(profile.get("cnpj_cpf", ""))
        ) or (profile.get("senha", "") if credentials.is_real_password(profile.get("senha")) else "")
        self.cert_input.value = profile.get("caminho_certificado", "")
        self.sheet_input.value = profile.get("caminho_relacao", "")
        self.folder_input.value = profile.get("pasta_xml", "")
        try:
            self.update()
        except RuntimeError:
            pass

    # ====== Validação ======

    def _clean_cnpj_cpf(self, value: str) -> str:
        """Remove caracteres não numéricos do CNPJ/CPF."""
        return re.sub(r"\D", "", value or "")

    def _set_field_error(self, field: ft.TextField, message: str | None):
        """Mostra a mensagem de erro embaixo do campo (ou limpa)."""
        field.error = message
        try:
            field.update()
        except RuntimeError:
            pass

    def validate_inputs(self) -> tuple[bool, str | None]:
        """
        Valida todos os campos do formulário.

        Returns:
            (True, None) se válido; (False, mensagem) caso contrário.
            Cada campo inválido mostra o próprio erro.
        """
        errors = []

        def check(field: ft.TextField, message: str | None):
            self._set_field_error(field, message)
            if message:
                errors.append(message)

        doc = self._clean_cnpj_cpf(self.cnpj_cpf_input.value)
        check(
            self.cnpj_cpf_input,
            None if len(doc) in (11, 14) else "Use 11 dígitos (CPF) ou 14 (CNPJ)",
        )

        cert = (self.cert_input.value or "").strip()
        check(
            self.cert_input.text_field,
            "Escolha o certificado" if not cert
            else None if os.path.isfile(cert)
            else "Certificado não encontrado nesse caminho",
        )

        check(
            self.password_input,
            None if (self.password_input.value or "").strip() else "Informe a senha do certificado",
        )

        sheet = (self.sheet_input.value or "").strip()
        check(
            self.sheet_input.text_field,
            "Escolha a planilha" if not sheet
            else None if os.path.isfile(sheet)
            else "Planilha não encontrada nesse caminho",
        )

        check(
            self.folder_input.text_field,
            None if (self.folder_input.value or "").strip() else "Escolha onde salvar os XMLs",
        )

        if errors:
            return (False, errors[0] if len(errors) == 1 else "Corrija os campos destacados")
        return (True, None)

    def get_values(self):
        """
        Retorna os valores dos campos.
        O CNPJ/CPF é retornado apenas com dígitos.
        """
        return {
            "cnpj_cpf": self._clean_cnpj_cpf(self.cnpj_cpf_input.value),
            "cert_path": (self.cert_input.value or "").strip(),
            "password": self.password_input.value,
            "sheet_path": (self.sheet_input.value or "").strip(),
            "folder_path": (self.folder_input.value or "").strip(),
        }
