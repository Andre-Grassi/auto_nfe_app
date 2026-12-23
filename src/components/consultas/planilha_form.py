import os

import flet as ft

try:
    import tomllib
except ImportError:
    import tomli as tomllib

import theme as t
from components.consultas.chaves import ler_chaves, resumo
from components.file_input import (
    CERTIFICATE_EXTENSIONS,
    SHEET_EXTENSIONS,
    FileInput,
    FileType,
)
from components.toml_editor_dialog import (
    TomlEditorDialog,
    TableConfig,
    FieldConfig,
)
from config import credentials
from utils.documentos import erro_documento, normalizar
from utils.pendencias import frase_do_que_falta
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
        # Chamado sem argumentos quando algo muda (a tela mostra o que falta)
        self.on_refresh = None

        # Editor das empresas (empresas_nfe.toml)
        self.profile_editor = TomlEditorDialog(
            page=self._page,
            file_path=EMPRESAS_NFE_PATH,
            title="Empresas para NF-e",
            config=[
                TableConfig(
                    key="empresas",
                    label="Empresas",
                    columns_per_row=3,  # Arquivos e pasta vão embaixo, um por linha
                    columns=[
                        FieldConfig(key="nome", label="Nome", expand=True),
                        FieldConfig(
                            key="cnpj_cpf", label="CNPJ/CPF", width=150, validate=erro_documento
                        ),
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
                        FieldConfig(
                            key="caminho_certificado",
                            label="Certificado A1",
                            file_picker=True,
                            extensions=CERTIFICATE_EXTENSIONS,
                            icon=ft.Icons.BADGE_OUTLINED,
                        ),
                        FieldConfig(
                            key="caminho_relacao",
                            label="Planilha com as chaves (opcional)",
                            file_picker=True,
                            extensions=SHEET_EXTENSIONS,
                            optional=True,
                            icon=ft.Icons.TABLE_CHART_OUTLINED,
                        ),
                        FieldConfig(key="pasta_xml", label="Salvar XMLs em", folder_picker=True),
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
        self.cnpj_cpf_input = t.text_field(
            "CNPJ ou CPF do destinatário", expand=True, on_change=self._form_changed
        )
        self.password_input = t.text_field(
            "Senha do certificado",
            password=True,
            can_reveal_password=True,
            expand=True,
            on_change=self._form_changed,
        )
        self.cert_input = FileInput(
            self._page,
            label="Certificado A1",
            icon=ft.Icons.BADGE_OUTLINED,
            pick_text="Escolher certificado",
            hint="Arquivo .pfx ou .p12 da empresa",
            extensions=CERTIFICATE_EXTENSIONS,
            on_refresh=self._form_changed,
        )
        self.sheet_input = FileInput(
            self._page,
            label="Planilha com as chaves",
            icon=ft.Icons.TABLE_CHART_OUTLINED,
            pick_text="Escolher planilha",
            hint="Excel, LibreOffice ou CSV",
            extensions=SHEET_EXTENSIONS,
            on_refresh=self._form_changed,
        )

        # --- Chaves digitadas, coladas ou lidas pelo leitor de código de barras ---
        self.keys_input = t.text_field(
            "Chaves de acesso",
            multiline=True,
            min_lines=6,
            max_lines=12,
            hint_text=(
                "Uma chave por linha, com ou sem espaços. Pode colar do Excel ou de "
                "um e-mail, ou ler o código de barras do DANFE com o leitor."
            ),
            text_style=ft.TextStyle(font_family=t.DISPLAY, size=15),
            on_change=self._on_keys_changed,
        )
        self.keys_summary = ft.Text(resumo(ler_chaves("")), size=t.SIZE_SMALL, color=t.MUTED)
        self.keys_box = ft.Column(
            [
                self.keys_input,
                ft.Row(
                    [
                        ft.Container(self.keys_summary, expand=True),
                        t.quiet_button("Limpar", on_click=self._clear_keys),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=4,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        # Origem das chaves: digitar/colar ou planilha
        self._source = "digitar"
        self._source_chips = {
            "digitar": self._source_chip("Digitar ou colar", "digitar"),
            "planilha": self._source_chip("Planilha", "planilha"),
        }
        self.folder_input = FileInput(
            self._page,
            label="Salvar XMLs em",
            icon=ft.Icons.FOLDER_OPEN_OUTLINED,
            file_type=FileType.FOLDER,
            hint="Pasta onde os arquivos baixados ficam",
            on_refresh=self._form_changed,
        )

        self.controls = [
            ft.Row(
                [self.company_dropdown, btn_edit_profiles],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row([self.cnpj_cpf_input, self.password_input], spacing=16),
            self.cert_input,
            ft.Column(
                [
                    ft.Row(
                        [t.section("Chaves de acesso"), ft.Container(expand=True),
                         *self._source_chips.values()],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self.keys_box,
                    self.sheet_input,
                ],
                spacing=10,
            ),
            self.folder_input,
        ]

        self._set_source("digitar")
        self._reload_profiles(auto_select=True)

    # ====== O que falta ======

    def _form_changed(self, e=None):
        if self.on_refresh:
            self.on_refresh()

    def missing(self) -> str:
        """Frase com o que falta preencher ("" quando está tudo pronto)."""
        items = []
        if not (self.cnpj_cpf_input.value or "").strip():
            items.append(("CNPJ ou CPF", "informar o CNPJ ou CPF"))
        if not (self.password_input.value or "").strip():
            items.append(("senha", "informar a senha do certificado"))
        if not self.cert_input.value.strip() or self.cert_input.error:
            items.append(("certificado", "escolher o certificado"))
        if self._source == "planilha":
            if not self.sheet_input.value.strip() or self.sheet_input.error:
                items.append(("planilha", "escolher a planilha"))
        elif not (self.keys_input.value or "").strip():
            items.append(("chaves de acesso", "digitar ou colar as chaves de acesso"))
        if not self.folder_input.value.strip():
            items.append(("pasta", "escolher a pasta dos XMLs"))
        return frase_do_que_falta(items)

    # ====== Origem das chaves ======

    def _source_chip(self, label: str, source: str) -> ft.OutlinedButton:
        return ft.OutlinedButton(
            content=ft.Text(label),
            on_click=lambda e: self._set_source(source),
        )

    def _set_source(self, source: str):
        """Mostra a caixa de chaves ou o seletor de planilha."""
        self._source = source
        self.keys_box.visible = source == "digitar"
        self.sheet_input.visible = source == "planilha"
        for key, chip in self._source_chips.items():
            active = key == source
            chip.style = ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=6),
                bgcolor=t.LEDGER_SOFT if active else None,
                side=ft.BorderSide(1, t.LEDGER if active else t.RULE),
                color=t.LEDGER if active else t.INK,
            )
        try:
            self.update()
        except RuntimeError:
            pass
        self._form_changed()

    def _on_keys_changed(self, e=None):
        """Atualiza a contagem enquanto o usuário digita ou cola."""
        self.keys_summary.value = resumo(ler_chaves(self.keys_input.value))
        if self.keys_input.error:
            self.keys_input.error = None  # O erro volta a aparecer ao baixar
        try:
            self.keys_input.update()
            self.keys_summary.update()
        except RuntimeError:
            pass
        self._form_changed()

    def _clear_keys(self, e=None):
        self.keys_input.value = ""
        self._on_keys_changed()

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
        # Empresa com planilha cadastrada abre na planilha; sem ela, na digitação
        self._set_source("planilha" if self.sheet_input.value else "digitar")
        self.folder_input.value = profile.get("pasta_xml", "")
        try:
            self.update()
        except RuntimeError:
            pass
        self._form_changed()

    # ====== Validação ======

    def _clean_cnpj_cpf(self, value: str) -> str:
        """Tira a pontuação do CNPJ/CPF (mantém letras do CNPJ alfanumérico)."""
        return normalizar(value)

    def _set_field_error(self, field: ft.TextField | FileInput, message: str | None):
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

        def check(field: ft.TextField | FileInput, message: str | None):
            self._set_field_error(field, message)
            if message:
                errors.append(message)

        check(self.cnpj_cpf_input, erro_documento(self.cnpj_cpf_input.value))

        cert = (self.cert_input.value or "").strip()
        check(
            self.cert_input,
            "Escolha o certificado" if not cert
            else None if os.path.isfile(cert)
            else "Certificado não encontrado nesse caminho",
        )

        check(
            self.password_input,
            None if (self.password_input.value or "").strip() else "Informe a senha do certificado",
        )

        if self._source == "planilha":
            sheet = (self.sheet_input.value or "").strip()
            check(
                self.sheet_input,
                "Escolha a planilha" if not sheet
                else None if os.path.isfile(sheet)
                else "Planilha não encontrada nesse caminho",
            )
        else:
            lidas = ler_chaves(self.keys_input.value)
            if lidas.problemas:
                linha, motivo = lidas.problemas[0]
                outras = len(lidas.problemas) - 1
                check(
                    self.keys_input,
                    f"Linha {linha}: {motivo}"
                    + (f" (e mais {outras})" if outras else ""),
                )
            elif not lidas.validas:
                check(self.keys_input, "Digite, cole ou leia ao menos uma chave")

        check(
            self.folder_input,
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
            "sheet_path": (self.sheet_input.value or "").strip()
            if self._source == "planilha" else "",
            # Só quando as chaves foram digitadas: já validadas e sem repetidas
            "chaves": ler_chaves(self.keys_input.value).validas
            if self._source == "digitar" else [],
            "folder_path": (self.folder_input.value or "").strip(),
        }
