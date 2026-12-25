import asyncio
import logging
import threading
from datetime import datetime

import flet as ft

from auto_nfe import ClientNfseWeb, CancelledException

import theme as t
from components.consultas.nfse_web_form import NfseWebForm, DATE_FORMAT
from components.run_ledger import RunLedger, format_cnpj
from components.toast import ToastManager
from config.paths import CHROME_PROFILE_PATH
from utils.trava import RunInProgress, RunLock

logger = logging.getLogger(__name__)


class NfsePanel(ft.Column):
    """Tela de download de NFS-e (relatórios e XML) pelo portal e-Nota."""

    def __init__(self, page: ft.Page, toast: ToastManager):
        super().__init__(spacing=24)
        self._page = page
        self.toast = toast
        self._cancel_event: threading.Event | None = None
        self._names: dict[str, str] = {}

        self.form = NfseWebForm(page)
        self.download_btn = t.primary_button(
            "Baixar do e-Nota", icon=ft.Icons.DOWNLOAD, on_click=self.handle_download
        )
        self.cancel_btn = t.quiet_button(
            "Cancelar", icon=ft.Icons.CLOSE, on_click=self.handle_cancel, color=t.STAMP
        )
        self.cancel_btn.visible = False
        self.missing_text = ft.Text("", size=t.SIZE_BODY, color=t.MUTED, expand=True)
        self.form.on_refresh = self._show_missing
        self.ledger = RunLedger(
            "empresas",
            format_id=format_cnpj,
            describe_id=lambda cnpj: self._names.get(cnpj, ""),
        )

        self.controls = [
            ft.Column(
                [
                    t.title("NFS-e"),
                    t.hint(
                        "Entra no e-Nota (Betha) com o usuário do escritório e baixa, "
                        "para cada empresa marcada, o relatório de notas e/ou os XMLs "
                        "do período. Uma janela do Chrome abre durante o processo."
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
        self._cancel_event = threading.Event()
        cancel_event = self._cancel_event

        def schedule(fn, *args):
            # Os callbacks vêm da thread do Selenium: agenda no loop da UI
            async def runner():
                fn(*args)

            self._page.run_task(runner)

        def make_item_callback(phase: str):
            def on_item(cnpj, status, detail):
                if status in ("erro", "sem_notas"):
                    detail = f"{phase}: {detail}" if detail else phase
                schedule(self.ledger.add_item, cnpj, status, detail)

            return on_item

        def on_progress(current, total):
            schedule(self.ledger.set_progress, current, total)

        data_inicial = datetime.strptime(form_data["data_inicial"], DATE_FORMAT).date()
        data_final = datetime.strptime(form_data["data_final"], DATE_FORMAT).date()

        phases = []
        if form_data["check_relatorio"]:
            phases.append(("Relatório", "consulta_relatorios"))
        if form_data["check_nota"]:
            phases.append(("XML", "exportar_notas_xml"))

        def run_phase(method_name: str, phase: str):
            # Criar o cliente abre o Chrome: fica fora da thread da UI
            client = ClientNfseWeb(
                usuario=form_data["usuario"],
                senha=form_data["senha"],
                cnpjs=form_data["cnpjs"],
                data_inicial=data_inicial,
                data_final=data_final,
                profile_path=CHROME_PROFILE_PATH,
                download_path=form_data["download_path"],
                headless=False,
            )
            return getattr(client, method_name)(
                callback_progress=on_progress,
                cancel_event=cancel_event,
                callback_item=make_item_callback(phase),
            )

        lock = RunLock("nfse", "app")
        try:
            lock.acquire()
            for phase, method_name in phases:
                self.ledger.set_status(
                    "Gerando relatórios de notas..." if phase == "Relatório"
                    else "Exportando notas em XML (o e-Nota leva alguns minutos)..."
                )
                await asyncio.to_thread(run_phase, method_name, phase)

            self.ledger.finish("ok", f"Arquivos em {form_data['download_path']}")
            self.toast.success("Download concluído")

        except CancelledException:
            self.ledger.finish("cancelado", "O que já foi baixado continua na pasta.")
        except RunInProgress as e:
            self.ledger.finish("erro", str(e))
        except PermissionError as e:
            # Login recusado pelo portal
            self.ledger.finish("erro", str(e))
        except Exception as e:
            logger.exception("Erro na consulta de NFS-e")
            self.ledger.finish("erro", str(e))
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
        self._names = self.form.company_names()
        self._set_running(True)
        self.ledger.start("Abrindo o Chrome...", folder=form_data["download_path"])
        self._page.run_task(self._run, form_data)

    def handle_cancel(self, e):
        if self._cancel_event:
            self._cancel_event.set()
        self.ledger.set_status("Cancelando depois da etapa em andamento...")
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
