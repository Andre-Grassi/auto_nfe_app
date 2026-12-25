"""Impede dois downloads do mesmo tipo ao mesmo tempo, entre o app e a CLI.

Dois downloads de NF-e gastariam a mesma cota da SEFAZ, e dois de NFS-e
brigariam pelo mesmo perfil do Chrome. A trava é do Windows, sobre um arquivo:
se o programa fechar ou travar, ela se solta sozinha.
"""

import json
import msvcrt
import os
import time
from datetime import datetime

from config.paths import APPDATA_DIR

# O byte travado fica longe do texto, para o arquivo continuar legível
_LOCK_OFFSET = 1 << 20


class RunInProgress(Exception):
    """Já existe um download deste tipo em andamento."""

    def __init__(self, info: dict):
        self.info = info
        where = info.get("onde") or "outro programa"
        since = info.get("desde", "")
        super().__init__(
            f"Já há um download em andamento ({where}"
            + (f", desde {since[11:16]}" if len(since) >= 16 else "")
            + "). Espere terminar ou cancele-o."
        )


class RunLock:
    """Trava de um tipo de download ("nfe" ou "nfse"). Use com `with`."""

    def __init__(self, kind: str, owner: str = "", folder: str = APPDATA_DIR):
        self._path = os.path.join(folder, f"download_{kind}.lock")
        self._owner = owner
        self._file = None

    def acquire(self) -> "RunLock":
        """
        Raises:
            RunInProgress: Se outro programa estiver baixando.
        """
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        file = open(self._path, "a+b")
        for attempt in range(3):
            try:
                self._lock(file, msvcrt.LK_NBLCK)
                break
            except OSError:
                # Pode ser só alguém consultando running(): tenta de novo
                if attempt < 2:
                    time.sleep(0.1)
        else:
            info = self._read(file)
            file.close()
            raise RunInProgress(info)

        file.truncate(0)
        info = {"onde": self._owner, "desde": datetime.now().isoformat(timespec="seconds")}
        file.write(json.dumps(info).encode())
        file.flush()
        self._file = file
        return self

    def release(self) -> None:
        if self._file:
            self._lock(self._file, msvcrt.LK_UNLCK)
            self._file.close()
            self._file = None

    def running(self) -> dict | None:
        """Quem está baixando agora, ou None."""
        if not os.path.exists(self._path):
            return None
        with open(self._path, "a+b") as file:
            try:
                self._lock(file, msvcrt.LK_NBLCK)
            except OSError:
                return self._read(file)
            self._lock(file, msvcrt.LK_UNLCK)
        return None

    @staticmethod
    def _lock(file, mode: int) -> None:
        file.seek(_LOCK_OFFSET)
        msvcrt.locking(file.fileno(), mode, 1)

    @staticmethod
    def _read(file) -> dict:
        file.seek(0)
        try:
            info = json.loads(file.read(4096))
            return info if isinstance(info, dict) else {}
        except (OSError, ValueError):
            return {}

    __enter__ = acquire

    def __exit__(self, *_exc) -> None:
        self.release()
