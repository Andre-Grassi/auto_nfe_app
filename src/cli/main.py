"""Interpreta os argumentos e transforma tudo, até os erros, em um JSON."""

import argparse
import datetime
import os
import signal
import sys
import threading
import traceback
from pathlib import Path

from cli import output as o
from cli.output import CleanLog, CliError, Output

LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA", "."), "AutoNfe", "logs")
_EXIT_CODES = """códigos de saída:
  0 deu certo            4 e-Nota recusou o acesso    7 outro download em andamento
  1 falha inesperada     5 terminou com pendências  130 cancelado
  2 comando errado       6 limite da SEFAZ
  3 falta configurar

Agentes de IA: leiam `autonfe guia` antes do primeiro download."""


class _Parser(argparse.ArgumentParser):
    """Erros de digitação também saem em JSON. Opções não aceitam abreviação."""

    def __init__(self, **kwargs):
        super().__init__(allow_abbrev=False, **kwargs)

    def error(self, message):
        raise CliError(o.USAGE, "comando_invalido", message, f"Veja `{self.prog} --help`.")


def _month(text: str) -> datetime.date:
    try:
        return datetime.datetime.strptime(text, "%Y-%m").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' não é um mês; use AAAA-MM") from None


def _date(text: str) -> datetime.date:
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' não é uma data; use AAAA-MM-DD") from None


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="autonfe",
        description="Baixa NF-e (SEFAZ) e NFS-e (e-Nota) das empresas salvas no app Auto NFe.",
        epilog=_EXIT_CODES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="store_true", help="mostra a versão")
    commands = parser.add_subparsers(dest="command", metavar="comando")

    commands.add_parser("guia", help="instruções para agentes de IA (texto)")
    commands.add_parser("status", help="o que está configurado e o que falta")
    commands.add_parser("empresas", help="empresas salvas no app")

    keys = commands.add_parser("chaves", help="chaves de acesso").add_subparsers(
        dest="action", metavar="ação", required=True)
    check = keys.add_parser("verificar", help="confere chaves sem acessar a SEFAZ")
    check.add_argument("arquivo", help="planilha, .txt com uma chave por linha, ou - para o stdin")

    nfe = commands.add_parser("nfe", help="notas de entrada, pela SEFAZ").add_subparsers(
        dest="action", metavar="ação", required=True)
    nfe_get = nfe.add_parser("baixar", help="baixa os XMLs (sem --confirmar, só mostra o plano)")
    nfe_get.add_argument("--empresa", required=True, help="CNPJ/CPF ou nome exato, como em `autonfe empresas`")
    nfe_get.add_argument("--chaves", metavar="ARQUIVO", help="planilha, .txt ou - (padrão: planilha salva na empresa)")
    nfe_get.add_argument("--chave", action="append", metavar="N", help="uma chave; pode repetir a opção")
    nfe_get.add_argument("--pasta", help="onde salvar (padrão: pasta da empresa)")

    nfse = commands.add_parser("nfse", help="notas de serviço, pelo e-Nota").add_subparsers(
        dest="action", metavar="ação", required=True)
    nfse_get = nfse.add_parser("baixar", help="baixa relatórios e XMLs (sem --confirmar, só mostra o plano)")
    who = nfse_get.add_mutually_exclusive_group(required=True)
    who.add_argument("--empresa", action="append", help="CNPJ/CPF ou nome exato; pode repetir a opção")
    who.add_argument("--todas", action="store_true", help="todas as empresas da lista de NFS-e")
    nfse_get.add_argument("--mes", type=_month, metavar="AAAA-MM", help="um mês inteiro")
    nfse_get.add_argument("--de", type=_date, metavar="AAAA-MM-DD", help="início do período")
    nfse_get.add_argument("--ate", type=_date, metavar="AAAA-MM-DD", help="fim do período")
    nfse_get.add_argument("--tipo", choices=["relatorio", "xml", "ambos"], default="ambos",
                          help="relatório em PDF, notas em XML ou ambos (padrão)")
    nfse_get.add_argument("--pasta", help="onde salvar (padrão: pasta salva no app)")

    for command in (nfe_get, nfse_get):
        command.add_argument("--confirmar", action="store_true", help="executa de verdade")
    return parser


def version() -> str:
    """Versão do app: do build (versao.txt) ou do pyproject.toml, no projeto."""
    here = Path(__file__).resolve().parent
    try:
        return (here / "versao.txt").read_text(encoding="utf-8").strip()
    except OSError:
        import tomllib

        with open(here.parents[1] / "pyproject.toml", "rb") as f:
            return tomllib.load(f)["project"]["version"]


def main(argv: list[str]) -> int:
    out = Output()
    name = "autonfe"
    real_stdout, real_stderr = sys.stdout, sys.stderr
    try:
        if hasattr(real_stdout, "reconfigure"):
            real_stdout.reconfigure(encoding="utf-8")  # Para --help e guia
        args = build_parser().parse_args(argv)
        name = " ".join(filter(None, [args.command, getattr(args, "action", None)])) or name

        if args.version:
            out.result("version", {"versao": version()})
            return o.OK
        if args.command is None:
            raise CliError(o.USAGE, "comando_invalido", "Falta o comando.",
                           "Veja `autonfe --help` ou `autonfe guia`.")
        if args.command == "guia":
            print((Path(__file__).parent / "guia.md").read_text(encoding="utf-8"))
            return o.OK

        # A biblioteca usa print: vai tudo para o log, e o stdout fica só com o JSON
        os.makedirs(LOG_DIR, exist_ok=True)
        log = os.path.join(LOG_DIR, f"cli_{datetime.datetime.now():%Y%m%d_%H%M%S}_{os.getpid()}.log")
        sys.stdout = sys.stderr = CleanLog(log, out)

        cancel = threading.Event()
        signal.signal(signal.SIGINT, lambda *_: cancel.set())
        out.result(name, _run(name, args, out, cancel))
        return o.OK

    except CliError as e:
        out.result(name, e.data, e)
        return e.exit_code
    except Exception as e:
        traceback.print_exc()
        out.result(name, None, CliError(
            o.UNEXPECTED, "falha_inesperada", f"{type(e).__name__}: {e}",
            f"Detalhes no log mais recente em {LOG_DIR}."))
        return o.UNEXPECTED
    finally:
        sys.stdout, sys.stderr = real_stdout, real_stderr


def _run(name: str, args, out: Output, cancel: threading.Event) -> dict:
    import tomllib

    from cli import commands  # Demora: carrega pandas e selenium

    function = {
        "status": commands.status,
        "empresas": commands.empresas,
        "chaves verificar": commands.chaves_verificar,
        "nfe baixar": commands.nfe_baixar,
        "nfse baixar": commands.nfse_baixar,
    }[name]
    try:
        return function(args, out, cancel)
    except tomllib.TOMLDecodeError as e:
        raise CliError(o.NOT_CONFIGURED, "configuracao_danificada",
                       f"Um arquivo de configuração do app está danificado: {e}",
                       "Peça ao usuário para abrir o app e refazer o cadastro.") from e
