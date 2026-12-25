import datetime
import json
import os
import signal
import subprocess
import sys

import pytest

import utils.compat  # noqa: F401
from auto_nfe import CancelledException
from auto_nfe.nfe import client_nfe
from auto_nfe.nfe.client_nfe import ClientNfe
from auto_nfe.nfe.quota import KeyQuota
from auto_nfe.utils.utils import chave_nfe_valida
from cli import commands, output as o
from cli.main import LOG_DIR, main
from config import credentials, paths
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from utils.trava import RunInProgress, RunLock

SENHA = "S3nha\"Çecreta"
CNPJ_A, CNPJ_B, CNPJ_C = "11222333000181", "11444777000161", "19131243000197"


def key(i):
    return next(f"{i:043d}{d}" for d in "0123456789" if chave_nfe_valida(f"{i:043d}{d}"))


KEYS = [key(i) for i in range(1, 31)]


def note(folder, chave, full=True):
    folder.mkdir(parents=True, exist_ok=True)
    body = (f'<nfeProc versao="4.00"><NFe><infNFe versao="4.00" Id="NFe{chave}"/></NFe></nfeProc>'
            if full else f"<resNFe><chNFe>{chave}</chNFe></resNFe>")
    path = folder / f"{chave[-6:]}_{'procNFe' if full else 'resNFe'}.xml"
    path.write_text(body)
    return str(path)


def make_pfx(path, days):
    private = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TESTE")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(private.public_key()).serial_number(1)
            .not_valid_before(now - datetime.timedelta(days=400))
            .not_valid_after(now + datetime.timedelta(days=days)).sign(private, hashes.SHA256()))
    path.write_bytes(pkcs12.serialize_key_and_certificates(
        b"t", private, cert, None, serialization.BestAvailableEncryption(SENHA.encode())))


@pytest.fixture(scope="session")
def certs(tmp_path_factory):
    folder = tmp_path_factory.mktemp("certs")
    make_pfx(folder / "bom.pfx", 100)
    make_pfx(folder / "vencido.pfx", -1)
    return folder


@pytest.fixture
def app(monkeypatch, tmp_path, certs):
    """App configurado com três empresas de NF-e e três de NFS-e."""
    os.makedirs(paths.APPDATA_DIR, exist_ok=True)
    if os.path.exists(paths.QUOTA_PATH):
        os.remove(paths.QUOTA_PATH)
    vault = {credentials.certificate_key(c): SENHA for c in (CNPJ_A, CNPJ_B, CNPJ_C)}
    vault[credentials.ENOTA_KEY] = SENHA

    class Vault:
        def get_password(self, service, name):
            return vault.get(name)

    monkeypatch.setattr(credentials, "_backend", Vault())
    folder = tmp_path / "São João"

    def company(name, cnpj, cert="bom.pfx"):
        return (f"[[empresas]]\nnome = '{name}'\ncnpj_cpf = '{cnpj}'\nsenha = ''\nselecionada = true\n"
                f"caminho_certificado = '{certs / cert}'\ncaminho_relacao = ''\npasta_xml = '{folder}'\n")

    sample = "[[empresas]]\nnome = 'Empresa Exemplo'\ncnpj_cpf = '00000000000000'\n"
    write(paths.EMPRESAS_NFE_PATH, sample + company("Padaria São João", CNPJ_A)
          + company("Mercado", CNPJ_B, "vencido.pfx") + company("mercado ", CNPJ_C))
    write(paths.EMPRESAS_NFSE_PATH, company("Padaria São João", CNPJ_A) + company("Mercado", CNPJ_B))
    write(paths.PROFILE_PATH, f"[nfse]\nusuario = 'u'\nsenha = ''\npasta_relatorio = '{folder}'\n")
    monkeypatch.setattr(commands.ClientNfseWeb, "_get_chrome_version", staticmethod(lambda: 140))
    return type("App", (), {"vault": vault, "folder": folder, "tmp": tmp_path})


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


@pytest.fixture
def run(capsys):
    def runner(*argv):
        code = main(list(argv))
        captured = capsys.readouterr()
        captured.out.encode("ascii")
        assert SENHA not in captured.out + captured.err
        assert json.dumps(SENHA)[1:-1] not in captured.out + captured.err
        body = json.loads(captured.out)
        assert body["ok"] == (code == 0) == ("erro" not in body)
        return code, body, [json.loads(line) for line in captured.err.splitlines()]
    return runner


@pytest.fixture
def sefaz(monkeypatch, app):
    """SEFAZ falsa: grava a nota, ou responde o que `answers` mandar."""
    calls, answers = [], {}

    async def no_wait(self, seconds, *_a, **_k):
        assert seconds < 60, "a CLI não pode ficar esperando a SEFAZ"

    def query(self, soap, xml, chave, folder):
        calls.append(chave)
        answer = answers.get(chave, "ok")
        if isinstance(answer, Exception):
            raise answer
        if answer == "ok":
            print("a biblioteca imprime", SENHA)
            note(app.folder, chave)
            return "138", ["procNFe_v4.00.xsd"]
        if answer == "resumo":
            note(app.folder, chave, full=False)
            return "138", ["resNFe_v1.01.xsd"]
        return answer, []

    monkeypatch.setattr(client_nfe, "create_soap_client", lambda *a: object())
    monkeypatch.setattr(ClientNfe, "_execute_ciencia_operacao", lambda self, c: calls.append("ciencia"))
    monkeypatch.setattr(ClientNfe, "_wait", no_wait)
    monkeypatch.setattr(ClientNfe, "_execute_chave_query", query)
    return type("Sefaz", (), {"calls": calls, "answers": answers,
                              "queried": property(lambda s: [c for c in calls if c != "ciencia"])})()


def keys_file(app, keys, name="chaves.txt"):
    path = app.tmp / name
    path.write_text("\n".join(keys), encoding="utf-8")
    return str(path)


# ====== Comandos locais ======


def test_status(app, run):
    code, body, _ = run("status")
    assert code == 0
    good, expired, _ = body["dados"]["nfe"]["empresas"]
    assert good["nome"] == "Padaria São João" and good["pronta"]
    assert not expired["pronta"] and "venceu" in expired["falta"][0]
    assert body["dados"]["nfse"]["pronta"]
    assert body["dados"]["em_andamento"] == {"nfe": None, "nfse": None}


def test_status_on_a_new_computer(app, run):
    app.vault.clear()
    for path in (paths.EMPRESAS_NFE_PATH, paths.EMPRESAS_NFSE_PATH, paths.PROFILE_PATH):
        os.remove(path)
    code, body, _ = run("status")
    assert code == 0 and body["dados"]["nfe"]["empresas"] == []
    assert len(body["dados"]["nfse"]["falta"]) == 4


def test_status_wrong_certificate_password(app, run):
    app.vault[credentials.certificate_key(CNPJ_A)] = "outra"
    company = run("status")[1]["dados"]["nfe"]["empresas"][0]
    assert "senha correta" in company["falta"][0]


def test_companies_skip_the_sample(app, run):
    _, body, _ = run("empresas")
    assert [e["cnpj_cpf"] for e in body["dados"]["nfe"]] == [CNPJ_A, CNPJ_B, CNPJ_C]


def test_blank_rows_are_not_companies(app, run):
    """Listas antigas podem ter linhas vazias, deixadas por "Adicionar Empresa"."""
    blank = "\n[[empresas]]\nnome = ''\ncnpj_cpf = ' '\nselecionada = true\n"
    for path in (paths.EMPRESAS_NFE_PATH, paths.EMPRESAS_NFSE_PATH):
        with open(path, "a", encoding="utf-8") as f:
            f.write(blank * 3)
    _, body, _ = run("empresas")
    assert [len(body["dados"][k]) for k in ("nfe", "nfse")] == [3, 2]
    _, body, _ = run("status")
    assert len(body["dados"]["nfe"]["empresas"]) == 3 and body["dados"]["nfse"]["empresas"] == 2


def test_damaged_settings(app, run):
    write(paths.EMPRESAS_NFE_PATH, "empresas = [")
    code, body, _ = run("empresas")
    assert code == o.NOT_CONFIGURED and body["erro"]["codigo"] == "configuracao_danificada"


@pytest.mark.parametrize("argv", [
    [], ["nada"], ["nfe"], ["nfe", "baixar"], ["nfse", "baixar", "--mes", "2026-11"],
    ["nfse", "baixar", "--todas"], ["nfse", "baixar", "--todas", "--mes", "11/2026"],
    ["nfse", "baixar", "--todas", "--mes", "2099-01"],
    ["nfse", "baixar", "--todas", "--mes", "2026-11", "--de", "2026-11-01"],
    ["nfse", "baixar", "--todas", "--de", "2026-11-30", "--ate", "2026-11-01"],
    ["nfe", "baixar", "--empresa", CNPJ_A, "--confirm"],
    ["nfe", "baixar", "--empresa", CNPJ_A],
    ["nfe", "baixar", "--empresa", CNPJ_A, "--chaves", "nao_existe.txt"],
    ["nfe", "baixar", "--empresa", CNPJ_A, "--chaves", "-"],
])
def test_wrong_commands_answer_in_json(app, run, monkeypatch, argv):
    monkeypatch.setattr("sys.stdin", open(os.devnull))
    code, body, _ = run(*argv)
    assert code == o.USAGE and body["erro"]["mensagem"]


def test_check_keys(app, run):
    path = keys_file(app, ["CHAVE", KEYS[0], KEYS[0], "123", KEYS[1]])
    code, body, _ = run("chaves", "verificar", path)
    assert code == o.INCOMPLETE
    assert body["dados"]["validas"] == KEYS[:2] and body["dados"]["repetidas"] == 1
    assert body["dados"]["invalidas"][0]["linha"] == 4
    assert run("chaves", "verificar", keys_file(app, KEYS[:3]))[0] == 0


# ====== NF-e ======


def test_plan_does_not_touch_sefaz(app, run, sefaz):
    code, body, _ = run("nfe", "baixar", "--empresa", "padaria sao joao", "--chave", KEYS[0])
    assert code == 0 and body["dados"]["executado"] is False
    assert body["dados"]["a_consultar"] == 1 and sefaz.calls == []


def test_download_and_repeat(app, run, sefaz):
    argv = ["nfe", "baixar", "--empresa", "11.222.333/0001-81", "--chaves",
            keys_file(app, KEYS[:2]), "--confirmar"]
    code, body, events = run(*argv)
    assert code == 0 and body["dados"]["executado"]
    for item in body["dados"]["itens"]:
        assert item["status"] == "baixado" and os.path.isfile(item["arquivo"])
    assert [e["atual"] for e in events if e["evento"] == "progresso"] == [1, 2]
    # Repetir não consulta de novo
    code, body, _ = run(*argv)
    assert code == 0 and len(sefaz.queried) == 2
    assert {i["status"] for i in body["dados"]["itens"]} == {"ja_baixada"}


def test_password_never_reaches_the_log(app, run, sefaz):
    run("nfe", "baixar", "--empresa", CNPJ_A, "--chave", KEYS[0], "--confirmar")
    logs = [open(os.path.join(LOG_DIR, n), encoding="utf-8").read() for n in os.listdir(LOG_DIR)]
    assert any("a biblioteca imprime ***" in text for text in logs)
    assert not any(SENHA in text for text in logs)


def test_limit_stops_and_resumes(app, run, sefaz):
    argv = ["nfe", "baixar", "--empresa", CNPJ_A, "--chaves", keys_file(app, KEYS[:25]), "--confirmar"]
    code, body, _ = run(*argv)
    assert code == o.SEFAZ_LIMIT and len(sefaz.queried) == 20
    assert body["dados"]["pendentes"] == KEYS[20:25]
    assert body["dados"]["retomar_em"] > datetime.datetime.now().isoformat()
    # Agente teimoso: nem consulta nem ciência a mais
    before = len(sefaz.calls)
    assert run(*argv)[0] == o.SEFAZ_LIMIT and len(sefaz.calls) == before
    assert run("status")[1]["dados"]["nfe"]["empresas"][0]["liberada_em"]
    # Uma hora depois, só o que faltava
    KeyQuota(paths.QUOTA_PATH).reset(CNPJ_A)
    assert run(*argv)[0] == 0 and sefaz.queried[20:] == KEYS[20:25]


def test_partial_results(app, run, sefaz):
    sefaz.answers.update({KEYS[1]: "resumo", KEYS[2]: RuntimeError(f"rede caiu {SENHA}")})
    code, body, _ = run("nfe", "baixar", "--empresa", CNPJ_A, "--confirmar",
                        "--chaves", keys_file(app, [*KEYS[:3], "Total: 15"]))
    assert code == o.INCOMPLETE
    assert sorted(i["status"] for i in body["dados"]["itens"]) == ["baixado", "erro", "invalida", "resumo"]
    # O resumo que ficou na pasta não conta como nota baixada
    assert run("nfe", "baixar", "--empresa", CNPJ_A, "--chave", KEYS[1])[1]["dados"]["a_consultar"] == 1


def test_sheet_with_a_total_line(app, run, sefaz):
    path = keys_file(app, ["Emitente;CHAVE DE ACESSO", f"X;{KEYS[0]}", "Total;1 nota"], "p.csv")
    code, body, _ = run("nfe", "baixar", "--empresa", CNPJ_A, "--chaves", path, "--confirmar")
    assert code == o.INCOMPLETE and sefaz.queried == KEYS[:1]
    path = keys_file(app, ["outra;coluna", "1;2"], "q.csv")
    assert run("nfe", "baixar", "--empresa", CNPJ_A, "--chaves", path)[0] == o.USAGE


def test_ambiguous_and_unknown_companies(app, run, sefaz):
    code, body, _ = run("nfe", "baixar", "--empresa", "Mercado", "--chave", KEYS[0], "--confirmar")
    assert code == o.USAGE and body["erro"]["codigo"] == "empresa_repetida"
    assert [e["cnpj_cpf"] for e in body["dados"]["opcoes"]] == [CNPJ_B, CNPJ_C]
    code, body, _ = run("nfe", "baixar", "--empresa", "Padaria", "--chave", KEYS[0], "--confirmar")
    assert body["erro"]["codigo"] == "empresa_nao_encontrada"
    assert [e["cnpj_cpf"] for e in body["dados"]["opcoes"]] == [CNPJ_A]
    assert sefaz.calls == []


def test_expired_certificate_or_no_password(app, run, sefaz):
    assert run("nfe", "baixar", "--empresa", CNPJ_B, "--chave", KEYS[0], "--confirmar")[0] == o.NOT_CONFIGURED
    app.vault.clear()
    assert run("nfe", "baixar", "--empresa", CNPJ_A, "--chave", KEYS[0], "--confirmar")[0] == o.NOT_CONFIGURED
    assert sefaz.calls == []


def test_busy(app, run, sefaz):
    argv = ["nfe", "baixar", "--empresa", CNPJ_A, "--chave", KEYS[0], "--confirmar"]
    with RunLock("nfe", "app"):
        code, body, _ = run(*argv)
        assert code == o.BUSY and "app" in body["erro"]["mensagem"] and sefaz.calls == []
        assert run("status")[1]["dados"]["em_andamento"]["nfe"]["onde"] == "app"
    assert run(*argv)[0] == 0


def test_ctrl_c_keeps_what_was_downloaded(app, run, sefaz, monkeypatch):
    query = ClientNfe._execute_chave_query

    def query_then_ctrl_c(self, soap, xml, chave, folder):
        if len(sefaz.queried) == 1:
            signal.raise_signal(signal.SIGINT)
        return query(self, soap, xml, chave, folder)

    monkeypatch.setattr(ClientNfe, "_execute_chave_query", query_then_ctrl_c)
    code, body, _ = run("nfe", "baixar", "--empresa", CNPJ_A, "--confirmar",
                        "--chaves", keys_file(app, KEYS[:5]))
    assert code == o.CANCELLED and len(sefaz.queried) == 2
    assert [i["status"] for i in body["dados"]["itens"]] == ["baixado"] * 2
    assert RunLock("nfe").running() is None


def test_lock_is_freed_when_the_program_dies(tmp_path):
    script = ("import sys,os,time;sys.path.insert(0,sys.argv[1]);from utils.trava import RunLock;"
              "lock=RunLock('nfe','x',sys.argv[2]).acquire();print('ok',flush=True);time.sleep(60)")
    src = os.path.dirname(os.path.dirname(commands.__file__))
    process = subprocess.Popen([sys.executable, "-c", script, src, str(tmp_path)], stdout=subprocess.PIPE)
    assert process.stdout.readline().strip() == b"ok"
    with pytest.raises(RunInProgress):
        RunLock("nfe", "y", str(tmp_path)).acquire()
    process.kill()
    process.wait()
    with RunLock("nfe", "y", str(tmp_path)):
        pass


# ====== NFS-e ======


@pytest.fixture
def enota(monkeypatch, app):
    """e-Nota falso. `answers[(cnpj, método)]` troca o resultado."""
    state = type("Enota", (), {"calls": [], "answers": {}, "error": None})()

    class Fake:
        _get_chrome_version = staticmethod(lambda: 140)

        def __init__(self, **kwargs):
            self.kwargs = kwargs
            state.calls.append(kwargs)

        def _run(self, method, callback_progress, cancel_event, callback_item):
            if state.error:
                raise state.error
            for n, cnpj in enumerate(self.kwargs["cnpjs"], 1):
                status = state.answers.get((cnpj, method), "baixado")
                if status == "baixado":
                    with open(os.path.join(self.kwargs["download_path"], f"{method} {cnpj} não.pdf"), "w"):
                        pass
                if status:
                    callback_item(cnpj, status, "")
                callback_progress(n, len(self.kwargs["cnpjs"]))

        def consulta_relatorios(self, **k):
            self._run("relatorio", **k)

        def exportar_notas_xml(self, **k):
            self._run("xml", **k)

    monkeypatch.setattr(commands, "ClientNfseWeb", Fake)
    return state


def test_nfse_plan(app, run, enota):
    code, body, _ = run("nfse", "baixar", "--todas", "--mes", "2026-11")
    assert code == 0 and enota.calls == [] and not app.folder.exists()
    assert body["dados"]["periodo"] == {"de": "2026-11-01", "ate": "2026-11-30"}


def test_nfse_download(app, run, enota):
    enota.answers[(CNPJ_B, "xml")] = "sem_notas"
    code, body, _ = run("nfse", "baixar", "--todas", "--mes", "2026-11", "--confirmar")
    assert code == 0 and len(body["dados"]["itens"]) == 4
    assert len(body["dados"]["arquivos"]) == 3
    assert all(os.path.isfile(p) for p in body["dados"]["arquivos"])


def test_nfse_silent_company_is_an_error(app, run, enota):
    enota.answers[(CNPJ_B, "xml")] = None
    code, body, _ = run("nfse", "baixar", "--empresa", CNPJ_B, "--de", "2026-11-01",
                        "--ate", "2026-11-10", "--tipo", "xml", "--confirmar")
    assert code == o.INCOMPLETE and body["dados"]["itens"][0]["status"] == "erro"
    assert enota.calls[0]["cnpjs"] == [CNPJ_B]


@pytest.mark.parametrize("error, code", [
    (PermissionError("login"), o.ACCESS_DENIED),
    (RuntimeError(f"caiu {SENHA}"), o.UNEXPECTED),
    (CancelledException("x"), o.CANCELLED),
])
def test_nfse_failures(app, run, enota, error, code):
    enota.error = error
    assert run("nfse", "baixar", "--todas", "--mes", "2026-11", "--confirmar")[0] == code
    assert RunLock("nfse").running() is None and len(enota.calls) == 1
