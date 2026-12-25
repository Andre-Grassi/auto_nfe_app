"""Contrato de saída da CLI: um JSON no stdout, progresso no stderr.

O JSON sai só com ASCII (acentos viram \\u00e7): o PowerShell 5.1 estragaria
os acentos, e um caminho com acento estragado não abre.
"""

import json
import sys

# Códigos de saída. Mudar um número quebra quem já usa a CLI
OK = 0
UNEXPECTED = 1
USAGE = 2
NOT_CONFIGURED = 3
ACCESS_DENIED = 4
INCOMPLETE = 5
SEFAZ_LIMIT = 6
BUSY = 7
CANCELLED = 130


class CliError(Exception):
    """Erro com código de saída, explicação e o que fazer."""

    def __init__(self, exit_code: int, code: str, message: str, hint: str = "", data=None):
        super().__init__(message)
        self.exit_code = exit_code
        self.code = code
        self.message = message
        self.hint = hint
        self.data = data


class Output:
    """Escreve o resultado e o progresso, sem nunca mostrar uma senha."""

    def __init__(self, stdout=None, stderr=None):
        self._stdout = stdout or sys.stdout
        self._stderr = stderr or sys.stderr
        self._secrets: set[str] = set()

    def hide(self, secret: str) -> str:
        """Registra uma senha para ser apagada de qualquer texto. Devolve a senha."""
        if secret:
            self._secrets.add(secret)
        return secret

    def clean(self, value):
        """Troca as senhas registradas por *** em textos, listas e dicionários."""
        if isinstance(value, str):
            for secret in sorted(self._secrets, key=len, reverse=True):
                value = value.replace(secret, "***")
            return value
        if isinstance(value, dict):
            return {k: self.clean(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.clean(v) for v in value]
        return value

    def event(self, kind: str, **fields) -> None:
        """Uma linha de progresso no stderr."""
        self._write(self._stderr, json.dumps({"evento": kind, **self.clean(fields)}))

    def result(self, command: str, data=None, error: CliError | None = None) -> None:
        """O resultado final, uma vez só, no stdout."""
        body = {"ok": error is None, "comando": command, "dados": self.clean(data)}
        if error is not None:
            body["erro"] = {
                "codigo": error.code,
                "mensagem": self.clean(error.message),
                "o_que_fazer": self.clean(error.hint),
            }
        self._write(self._stdout, json.dumps(body, indent=2))

    @staticmethod
    def _write(stream, text: str) -> None:
        try:
            stream.write(text + "\n")
            stream.flush()
        except OSError:
            pass  # Quem chamou fechou a leitura: o download continua


class CleanLog:
    """Arquivo de log que recebe os `print` da biblioteca, sem as senhas."""

    encoding = "utf-8"

    def __init__(self, path: str, output: Output):
        self._file = open(path, "a", encoding="utf-8", errors="replace")
        self._output = output

    def write(self, text: str) -> int:
        self._file.write(self._output.clean(text))
        return len(text)

    def flush(self) -> None:
        self._file.flush()

    def isatty(self) -> bool:
        return False
