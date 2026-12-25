import logging
import threading

import flet as ft

from auto_nfe import ClientNfe, CancelledException
from auto_nfe.nfe.quota import KeyQuota

import theme as t
from components.consultas.planilha_form import PlanilhaForm
from components.run_ledger import RunLedger, format_chave
from components.toast import ToastManager
from config.paths import QUOTA_PATH
from utils.trava import RunInProgress, RunLock

logger = logging.getLogger(__name__)


class NfePanel(ft.Column):
    """Tela de download de NF-e de entrada a partir de uma planilha de chaves."""

    def __init__(self, page: ft.Page, toast: ToastManager):
        super().__init__(spacing=24)
        self._page = page
        self.toast = toast
        self._cancel_event: threading.Event | None = None

        self.form = PlanilhaForm(page)
        self.download_btn = t.primary_button(
            "Baixar XMLs", icon=ft.Icons.DOWNLOAD, on_click=self.handle_download
        )
        self.cancel_btn = t.quiet_button(
            "Cancelar", icon=ft.Icons.CLOSE, on_click=self.handle_cancel, color=t.STAMP
        )
        self.cancel_btn.visible = False
        self.missing_text = ft.Text("", size=t.SIZE_BODY, color=t.MUTED, expand=True)
        self.form.on_refresh = self._show_missing
        self.ledger = RunLedger("chaves", format_id=format_chave)

        self.controls = [
            ft.Column(
                [
                    t.title("NF-e de entrada"),
                    t.hint(
                        "Baixa o XML de cada chave de acesso, digitada ou de uma planilha, já registrando "
                        "a ciência da operação. A SEFAZ permite 20 consultas por hora; "
                        "o app espera sozinho quando o limite é atingido."
                    ),
                ],
                spacing=6,
            ),
            t.sheet(self.form),
            ft.Row([self.download_btn, self.cancel_btn, self.missing_text], spacing=16),
            self.ledger,
        ]
        self._show_missing()

    @property
    def is_running(self) -> bool:
        return self._cancel_event is not None

    async def _run(self, form_data: dict):
        """Executa a consulta. As chamadas à SEFAZ rodam em threads na biblioteca."""
        self._cancel_event = threading.Event()

        # Callbacks podem vir de outra thread: agenda a atualização no loop da UI
        def on_progress(current, total):
            self._page.run_task(self._async(self.ledger.set_progress), current, total)

        def on_status(message: str):
            self._page.run_task(self._async(self.ledger.set_status), message, True)

        def on_item(chave, status, detail):
            self._page.run_task(self._async(self.ledger.add_item), chave, status, detail)

        doc = form_data["cnpj_cpf"]
        lock = RunLock("nfe", "app")
        try:
            lock.acquire()
            client = ClientNfe(
                cnpj=doc if len(doc) == 14 else "",
                cpf=doc if len(doc) == 11 else "",
                cert_pfx_path=form_data["cert_path"],
                cert_password=form_data["password"],
                quota=KeyQuota(QUOTA_PATH),
            )
            callbacks = dict(
                callback_progress=on_progress,
                callback_status=on_status,
                cancel_event=self._cancel_event,
                callback_item=on_item,
            )
            if form_data["chaves"]:
                result = await client.consulta_chaves(
                    form_data["chaves"], form_data["folder_path"], **callbacks
                )
            else:
                result = await client.consulta_planilha(
                    form_data["sheet_path"], form_data["folder_path"], **callbacks
                )
            report_path = result.get("relatorio")
            self.ledger.finish(
                "ok",
                f"Relatório da execução salvo em {report_path}"
                if report_path
                else "Não foi possível salvar o relatório; anote os resultados desta tela.",
            )
            self.toast.success("Download concluído")

        except CancelledException:
            self.ledger.finish(
                "cancelado", "O que já foi baixado continua na pasta."
            )
        except RunInProgress as e:
            self.ledger.finish("erro", str(e))
        except ValueError as e:
            # Erros de dados (planilha sem a coluna, CNPJ inválido)
            self.ledger.finish("erro", str(e))
        except Exception as e:
            logger.exception("Erro na consulta de NF-e")
            message = str(e)
            if "password" in message.lower() or "mac" in message.lower():
                message = "Não foi possível abrir o certificado. Confira a senha."
            self.ledger.finish("erro", message)
        finally:
            lock.release()
            self._cancel_event = None
            self._set_running(False)

    def handle_download(self, e):
        is_valid, error_msg = self.form.validate_inputs()
        if not is_valid:
            self.toast.error(error_msg)
            return

        form_data = self.form.get_values()
        self._set_running(True)
        self.ledger.start("Conectando à SEFAZ...", folder=form_data["folder_path"])
        self._page.run_task(self._run, form_data)

    def handle_cancel(self, e):
        if self._cancel_event:
            self._cancel_event.set()
        self.ledger.set_status("Cancelando depois da consulta em andamento...")
        self.cancel_btn.disabled = True
        self.cancel_btn.update()

    def _show_missing(self):
        """Diz ao lado do botão o que ainda falta preencher."""
        self.missing_text.value = "" if self.is_running else self.form.missing()
        try:
            self.missing_text.update()
        except RuntimeError:
            pass  # A tela ainda não foi aberta

    def _set_running(self, running: bool):
        self.download_btn.disabled = running
        self.cancel_btn.visible = running
        self.cancel_btn.disabled = False
        self.form.disabled = running
        self.form.opacity = 0.55 if running else 1
        self.missing_text.visible = not running
        try:
            self.update()
        except RuntimeError:
            pass

    @staticmethod
    def _async(fn):
        """Embrulha uma função comum para ser agendada com page.run_task."""

        async def runner(*args):
            fn(*args)

        return runner
