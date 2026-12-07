"""Composição da janela principal a partir dos módulos de interface."""

import queue
import sys
import threading
import webbrowser
from tkinter import Label, Tk
from tkinter import ttk

from tsart_extractor.core import app_logging as logger
from tsart_extractor.core.settings import PROJECT_DIR
from tsart_extractor.persistence import repository as storage
from tsart_extractor.services.cabecalho_pdf import carregar_cabecalho
from tsart_extractor.services.certificates import CertEntry
from tsart_extractor.services.nfse_api import NFSeClient
from tsart_extractor.services.updates import GITHUB_URL, matches_github
from tsart_extractor.ui.cabecalho_pdf import CabecalhoPDFMixin
from tsart_extractor.ui.certificates import CertificateMixin
from tsart_extractor.ui.events import EventMixin
from tsart_extractor.ui.exports import ExportMixin
from tsart_extractor.ui.layout import LayoutMixin
from tsart_extractor.ui.notes import NotesMixin
from tsart_extractor.ui.progress_dialog import ProgressDialogMixin
from tsart_extractor.ui.synchronization import SynchronizationMixin
from tsart_extractor.ui.windowing import WindowingMixin


class App(
    WindowingMixin,
    ProgressDialogMixin,
    LayoutMixin,
    CabecalhoPDFMixin,
    CertificateMixin,
    SynchronizationMixin,
    NotesMixin,
    ExportMixin,
    EventMixin,
):
    COLORS = {
        "canvas": "#F3F4F1",
        "surface": "#FFFFFF",
        "surface_alt": "#F8F9F7",
        "border": "#DDE1DA",
        "text": "#202522",
        "muted": "#66706A",
        "accent": "#315C4C",
        "accent_hover": "#25483C",
        "success": "#2F7A55",
        "warning": "#A66B16",
        "danger": "#A9433B",
        "selection": "#DDEBE5",
    }

    def __init__(self, root: Tk):
        self.root = root
        self.root.title("TSartExtractor - Notas Fiscais de Serviço")
        self.root.geometry("1360x820")
        self.root.minsize(1080, 680)
        self._load_brand_assets()

        self.client: NFSeClient | None = None
        self.gui_queue: queue.Queue = queue.Queue()
        self.notas_atuais = []
        self.cabecalho_pdf = carregar_cabecalho()
        self._cert_entries: list[CertEntry] = []

        self._busca_cancelar: threading.Event | None = None
        self._modal_top = None
        self._modal_progress: ttk.Progressbar | None = None
        self._modal_status: Label | ttk.Label | None = None
        self._modal_cancel_event: threading.Event | None = None
        self._modal_determinate = False
        self._export_cancelar: threading.Event | None = None

        self.sincronizado = False
        self.periodo_sincronizado: tuple[str, str] | None = None
        self._sync_periodo_atual: tuple[str, str] | None = None
        self._sync_signature_atual: tuple[str, str, str, str] | None = None
        self._last_sync_signature: tuple[str, str, str, str] | None = None
        self._last_sync_completed_at: float | None = None

        storage.init_db()
        self._build_layout()
        self._poll_queue()
        self._reload_certs()
        self._check_for_updates()

    def _check_for_updates(self):
        if getattr(sys, "frozen", False):
            self.update_btn.config(text="Ver projeto no GitHub", command=self._open_github)
            return
        self.update_btn.config(text="Consultando GitHub…", state="disabled")

        def worker():
            try:
                matches = matches_github(PROJECT_DIR)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                logger.log_error("Verificação de versão no GitHub", exc)
                matches = None
            self.gui_queue.put(("github_version", matches))

        threading.Thread(target=worker, daemon=True).start()

    def _show_update_status(self, matches):
        if matches is None:
            text = "GitHub indisponível · Tentar de novo"
        elif matches:
            text = "Código atualizado"
        else:
            text = "Versão diferente · Ver GitHub"
        command = self._open_github if matches is False else self._check_for_updates
        self.update_btn.config(text=text, state="normal", command=command)

    def _open_github(self):
        webbrowser.open(GITHUB_URL)
