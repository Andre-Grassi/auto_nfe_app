"""O que cada comando da CLI faz. Usa as empresas e senhas salvas no app."""

import asyncio
import calendar
import datetime
import glob
import os
import re
import sys
import threading
import unicodedata

from auto_nfe import CancelledException, ClientNfe, ClientNfseWeb
from auto_nfe.nfe.quota import RATE_KEYS_PER_HOUR, KeyQuota
from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates

from cli import output as o
from cli.output import CliError, Output
from config import empresas as saved
from config.paths import CHROME_PROFILE_PATH, QUOTA_PATH
from utils.chaves import ChavesLidas, ler_chaves
from utils.documentos import erro_documento, normalizar
from utils.trava import RunInProgress, RunLock

OWNER = "linha de comando"
SHEETS = (".xlsx", ".xls", ".ods", ".csv")
KINDS = {"relatorio": "consulta_relatorios", "xml": "exportar_notas_xml"}
_SAVE_IN_APP = "Peça ao usuário para preencher no app Auto NFe, em "
_NFE_EDITOR = _SAVE_IN_APP + "NF-e de entrada > Editar empresas."
_NFSE_EDITOR = _SAVE_IN_APP + "NFS-e."


# ====== Consultas locais ======


def status(args, out: Output, cancel) -> dict:
    """O que está configurado e o que falta, sem acessar SEFAZ nem e-Nota."""
    quota = KeyQuota(QUOTA_PATH)
    nfe = []
    for row in saved.empresas_nfe():
        doc = normalizar(row.get("cnpj_cpf", ""))
        missing, expires = _nfe_missing(row, out)
        wait = quota.wait_seconds(doc)
        nfe.append(
            {
                "nome": row.get("nome", ""),
                "cnpj_cpf": doc,
                "pronta": not missing,
                "falta": missing,
                "certificado_vence_em": expires,
                "consultas_na_ultima_hora": quota.used(doc),
                "limite_por_hora": RATE_KEYS_PER_HOUR,
                "liberada_em": _in_seconds(wait) if wait else None,
            }
        )

    access = saved.acesso_enota()
    out.hide(access["senha"])
    nfse_missing = []
    if not access["usuario"]:
        nfse_missing.append("usuário do e-Nota")
    if not access["senha"]:
        nfse_missing.append("senha do e-Nota")
    if not access["pasta"]:
        nfse_missing.append("pasta padrão (ou use --pasta)")
    if not saved.empresas_nfse():
        nfse_missing.append("empresas na lista da NFS-e")
    chrome = ClientNfseWeb._get_chrome_version()
    if chrome is None:
        nfse_missing.append("Google Chrome instalado")

    return {
        "nfe": {"empresas": nfe},
        "nfse": {
            "pronta": not nfse_missing,
            "falta": nfse_missing,
            "empresas": len(saved.empresas_nfse()),
            "pasta": access["pasta"],
            "chrome": chrome,
        },
        "em_andamento": {k: RunLock(k).running() for k in ("nfe", "nfse")},
    }


def empresas(args, out: Output, cancel) -> dict:
    """Empresas salvas no app, por tipo de nota."""
    return {
        "nfe": [
            {
                "nome": row.get("nome", ""),
                "cnpj_cpf": normalizar(row.get("cnpj_cpf", "")),
                "planilha": row.get("caminho_relacao", ""),
                "pasta": row.get("pasta_xml", ""),
            }
            for row in saved.empresas_nfe()
        ],
        "nfse": [
            {"nome": row.get("nome", ""), "cnpj_cpf": normalizar(row.get("cnpj_cpf", ""))}
            for row in saved.empresas_nfse()
        ],
    }


def chaves_verificar(args, out: Output, cancel) -> dict:
    """Confere as chaves de um arquivo sem gastar consultas da SEFAZ."""
    read = _read_keys(args.arquivo)
    data = {
        "validas": read.validas,
        "invalidas": [{"linha": line, "motivo": reason} for line, reason in read.problemas],
        "repetidas": read.repetidas,
    }
    if read.problemas or not read.validas:
        raise CliError(
            o.INCOMPLETE,
            "chaves_invalidas" if read.problemas else "sem_chaves",
            f"{len(read.problemas)} chave(s) com erro"
            if read.problemas
            else "O arquivo não tem nenhuma chave de acesso.",
            "Confira as linhas indicadas com o usuário; não invente dígitos.",
            data,
        )
    return data


# ====== NF-e ======


def nfe_baixar(args, out: Output, cancel: threading.Event) -> dict:
    """Baixa os XMLs das chaves de uma empresa, registrando a ciência."""
    row = _find(args.empresa, saved.empresas_nfe(), "NF-e")
    doc = normalizar(row.get("cnpj_cpf", ""))
    folder = args.pasta or row.get("pasta_xml") or ""
    folder = os.path.abspath(folder) if folder else ""

    missing, _ = _nfe_missing(row, out, folder=folder)
    if missing:
        raise CliError(
            o.NOT_CONFIGURED, "configuracao_incompleta",
            f"{row.get('nome') or doc}: falta {'; '.join(missing)}.", _NFE_EDITOR,
        )

    read = _nfe_keys(args, row)
    before = _saved_notes(folder)
    to_query = [c for c in read.validas if c not in before]
    quota = KeyQuota(QUOTA_PATH)
    wait = quota.wait_seconds(doc)
    items = [
        {"chave": None, "status": "invalida", "detalhe": f"Linha {line}: {reason}"}
        for line, reason in read.problemas
    ] + [
        {"chave": c, "status": "ja_baixada", "arquivo": before[c]}
        for c in read.validas if c in before
    ]
    data = {
        "executado": False,
        "empresa": {"nome": row.get("nome", ""), "cnpj_cpf": doc},
        "pasta": folder,
        "a_consultar": len(to_query),
        "consultas_livres_agora": 0 if wait else RATE_KEYS_PER_HOUR - quota.used(doc),
        "itens": items,
    }
    if not read.validas and not items:
        raise CliError(o.USAGE, "sem_chaves", "Nenhuma chave de acesso para baixar.",
                       "Informe --chaves <arquivo> ou --chave <44 dígitos>.", data)
    if not args.confirmar:
        data["aviso"] = (
            "Nada foi feito. Com --confirmar, a ciência da operação de cada nota é "
            "registrada na SEFAZ em nome da empresa, e isso não pode ser desfeito."
        )
        return data

    data["executado"] = True
    if to_query:
        with _lock("nfe"):
            _query_sefaz(row, doc, folder, to_query, quota, data, out, cancel)
    return _finish_nfe(data)


def _query_sefaz(row, doc, folder, to_query, quota, data, out: Output, cancel) -> None:
    """Consulta as chaves e completa `data` com o resultado de cada uma."""
    by_key: dict[str, dict] = {}

    def on_item(chave, status, detail):
        item = {"chave": chave, "status": status}
        if detail:
            item["detalhe"] = detail
        by_key[chave] = item
        out.event("item", **item)

    client = ClientNfe(
        cert_pfx_path=row["caminho_certificado"],
        cert_password=saved.senha_certificado(row),
        cnpj=doc if len(doc) == 14 else "",
        cpf=doc if len(doc) == 11 else "",
        quota=quota,
    )
    try:
        result = asyncio.run(
            client.consulta_chaves(
                to_query,
                folder,
                callback_progress=lambda n, total: out.event("progresso", atual=n, total=total),
                callback_status=lambda text: out.event("aviso", mensagem=text),
                cancel_event=cancel,
                callback_item=on_item,
                stop_on_limit=True,
            )
        )
        data["relatorio"] = result["relatorio"]
        data["pendentes"] = result["pendentes"]
        if result["pendentes"]:
            data["retomar_em"] = _in_seconds(quota.wait_seconds(doc))
    except CancelledException:
        raise _cancelled(data) from None
    except Exception as e:
        raise CliError(
            o.UNEXPECTED, "falha_sefaz", f"A consulta à SEFAZ falhou: {e}",
            "Confira a internet. O mesmo comando pode ser repetido: o que já foi "
            "baixado não é consultado de novo.", data,
        ) from e
    finally:
        after = _saved_notes(folder)
        for chave, item in by_key.items():
            if chave in after:
                item["arquivo"] = after[chave]
        data["itens"] += by_key.values()


def _finish_nfe(data: dict) -> dict:
    """Devolve `data`, ou um erro explicando o que ficou para trás."""
    if data.get("pendentes"):
        raise CliError(
            o.SEFAZ_LIMIT, "limite_sefaz",
            f"Limite da SEFAZ: {len(data['pendentes'])} chave(s) ficaram para depois.",
            f"Repita o mesmo comando depois de {data['retomar_em']}. Antes disso, "
            "não consulte esta empresa por nenhum meio.", data,
        )
    bad = [i for i in data["itens"] if i["status"] in ("erro", "invalida", "resumo")]
    if bad:
        only_summary = all(i["status"] == "resumo" for i in bad)
        raise CliError(
            o.INCOMPLETE, "terminou_com_pendencias",
            f"{len(bad)} de {len(data['itens'])} chave(s) sem o XML completo.",
            "A SEFAZ libera o XML completo alguns dias depois da ciência: repita então."
            if only_summary else "Veja o detalhe de cada item.", data,
        )
    return data


def _nfe_missing(row: dict, out: Output, folder: str | None = None) -> tuple[list[str], str | None]:
    """O que falta para baixar desta empresa, e a validade do certificado."""
    missing = []
    problem = erro_documento(row.get("cnpj_cpf", ""))
    if problem:
        missing.append(f"CNPJ/CPF correto ({problem})")
    if not (folder if folder is not None else row.get("pasta_xml")):
        missing.append("pasta dos XMLs (ou use --pasta)")

    password = out.hide(saved.senha_certificado(row))
    if not password:
        missing.append("senha do certificado")
    path = row.get("caminho_certificado") or ""
    if not os.path.isfile(path):
        missing.append(f"certificado ({'não encontrado em ' + path if path else 'não escolhido'})")
        return missing, None
    if not password:
        return missing, None

    try:
        with open(path, "rb") as f:
            _, certificate, _ = load_key_and_certificates(f.read(), password.encode("utf-8"))
        expires = certificate.not_valid_after_utc
    except Exception:
        missing.append("senha correta do certificado (a salva não abre o arquivo)")
        return missing, None
    if expires < datetime.datetime.now(datetime.timezone.utc):
        missing.append(f"certificado válido (venceu em {expires:%d/%m/%Y})")
    return missing, expires.date().isoformat()


def _nfe_keys(args, row: dict) -> ChavesLidas:
    """Chaves do comando ou, sem elas, da planilha salva na empresa."""
    if args.chave or args.chaves:
        read = _read_keys(args.chaves) if args.chaves else ChavesLidas()
        typed = ler_chaves("\n".join(args.chave or []))
        read.validas += [c for c in typed.validas if c not in read.validas]
        read.problemas += typed.problemas
        return read
    if row.get("caminho_relacao"):
        return _read_keys(row["caminho_relacao"])
    raise CliError(o.USAGE, "sem_chaves", "Esta empresa não tem planilha de chaves salva.",
                   "Informe --chaves <arquivo> ou --chave <44 dígitos>.")


def _read_keys(source: str) -> ChavesLidas:
    """Lê chaves de planilha, de texto ou do stdin ("-")."""
    if source == "-":
        return ler_chaves(sys.stdin.read())
    if not os.path.isfile(source):
        raise CliError(o.USAGE, "arquivo_nao_encontrado", f"Arquivo não encontrado: {source}",
                       "Confira o caminho das chaves.")
    if source.lower().endswith(SHEETS):
        try:
            sheet = ClientNfe._read_keys_sheet(source)
        except ValueError as e:
            raise CliError(o.USAGE, "planilha_invalida", str(e),
                           "Use uma planilha com a coluna CHAVE DE ACESSO ou um .txt com uma chave por linha.") from e
        column = sheet["CHAVE DE ACESSO"].fillna("").astype(str)
        return ler_chaves("\n".join(re.sub(r"[\r\n]+", " ", cell) for cell in column))
    with open(source, encoding="utf-8-sig", errors="replace") as f:
        return ler_chaves(f.read())


def _saved_notes(folder: str) -> dict[str, str]:
    """Chave -> arquivo, das notas completas (não resumos) que estão na pasta."""
    notes = {}
    for path in glob.glob(os.path.join(glob.escape(folder), "*.xml")):
        try:
            with open(path, "rb") as f:
                content = f.read()
        except OSError:
            continue
        match = re.search(rb'<infNFe\b[^>]*\bId="NFe(\d{44})"', content)
        # nfeProc é a nota com o protocolo; resumos e eventos não têm
        if match and b"nfeProc" in content:
            notes[match.group(1).decode()] = path
    return notes


# ====== NFS-e ======


def nfse_baixar(args, out: Output, cancel: threading.Event) -> dict:
    """Baixa relatórios e/ou XMLs do e-Nota para as empresas escolhidas."""
    rows = saved.empresas_nfse()
    if args.empresa:
        rows = [_find(text, rows, "NFS-e") for text in args.empresa]
    names = {normalizar(r.get("cnpj_cpf", "")): r.get("nome", "") for r in rows}
    names.pop("", None)
    start, end = _period(args)
    access = saved.acesso_enota()
    out.hide(access["senha"])
    folder = args.pasta or access["pasta"]

    missing = [
        label
        for label, value in (
            ("usuário do e-Nota", access["usuario"]),
            ("senha do e-Nota", access["senha"]),
            ("pasta (ou use --pasta)", folder),
            ("empresas na lista da NFS-e", names),
        )
        if not value
    ]
    if missing:
        raise CliError(o.NOT_CONFIGURED, "configuracao_incompleta",
                       f"Falta {'; '.join(missing)}.", _NFSE_EDITOR)

    folder = os.path.abspath(folder)
    kinds = list(KINDS) if args.tipo == "ambos" else [args.tipo]
    data = {
        "executado": False,
        "periodo": {"de": start.isoformat(), "ate": end.isoformat()},
        "tipos": kinds,
        "pasta": folder,
        "empresas": [{"nome": n, "cnpj_cpf": c} for c, n in names.items()],
    }
    if not args.confirmar:
        data["aviso"] = (
            "Nada foi feito. Com --confirmar, uma janela do Chrome abre, entra no "
            "e-Nota com o usuário salvo e baixa os arquivos; leva alguns minutos."
        )
        return data

    data |= {"executado": True, "itens": [], "arquivos": []}
    with _lock("nfse"):
        os.makedirs(folder, exist_ok=True)
        before = set(os.listdir(folder))
        try:
            for kind in kinds:
                _run_enota(kind, access, names, start, end, folder, data, out, cancel)
        finally:
            data["arquivos"] = [
                os.path.join(folder, name)
                for name in sorted(set(os.listdir(folder)) - before)
                if not name.endswith((".crdownload", ".tmp"))
            ]

    bad = [i for i in data["itens"] if i["status"] not in ("baixado", "sem_notas")]
    if bad:
        raise CliError(o.INCOMPLETE, "terminou_com_pendencias",
                       f"{len(bad)} de {len(data['itens'])} download(s) falharam.",
                       "Veja o detalhe de cada item e repita só essas empresas, com --empresa.", data)
    return data


def _run_enota(kind, access, names, start, end, folder, data, out: Output, cancel) -> None:
    """Uma etapa (relatórios ou XMLs) para todas as empresas."""
    results: dict[str, dict] = {}

    def on_item(cnpj, status, detail):
        item = {"cnpj_cpf": cnpj, "nome": names.get(cnpj, ""), "tipo": kind, "status": status}
        if detail:
            item["detalhe"] = detail
        results[cnpj] = item
        out.event("item", **item)

    out.event("aviso", mensagem=f"Abrindo o Chrome para baixar: {kind}")
    try:
        client = ClientNfseWeb(
            usuario=access["usuario"], senha=access["senha"], cnpjs=list(names),
            data_inicial=start, data_final=end,
            profile_path=CHROME_PROFILE_PATH, download_path=folder, headless=False,
        )
        getattr(client, KINDS[kind])(
            callback_progress=lambda n, total: out.event("progresso", tipo=kind, atual=n, total=total),
            cancel_event=cancel,
            callback_item=on_item,
        )
    except CancelledException:
        raise _cancelled(data) from None
    except PermissionError as e:
        raise CliError(o.ACCESS_DENIED, "acesso_recusado", str(e),
                       "Não tente de novo: repetir a senha errada pode bloquear o usuário. "
                       "Peça ao usuário para conferir o acesso salvo no app.", data) from e
    except Exception as e:
        raise CliError(o.UNEXPECTED, "falha_enota", f"O e-Nota falhou: {e}",
                       "O portal pode estar fora do ar. Tente uma vez mais em alguns minutos.",
                       data) from e
    finally:
        data["itens"] += results.values()

    # Empresa sem nenhuma resposta não pode passar por baixada
    data["itens"] += [
        {"cnpj_cpf": c, "nome": n, "tipo": kind, "status": "erro",
         "detalhe": "O e-Nota não confirmou esta empresa; confira a pasta"}
        for c, n in names.items() if c not in results
    ]


def _period(args) -> tuple[datetime.date, datetime.date]:
    """Período do comando. O mês atual vai até hoje, como no app."""
    today = datetime.date.today()
    if args.mes:
        if args.de or args.ate:
            raise CliError(o.USAGE, "periodo_invalido", "Use --mes ou --de/--ate, não os dois.")
        start = args.mes
        end = min(today, start.replace(day=calendar.monthrange(start.year, start.month)[1]))
    elif args.de and args.ate:
        start, end = args.de, args.ate
    else:
        raise CliError(o.USAGE, "periodo_invalido", "Falta o período.",
                       "Use --mes AAAA-MM, ou --de AAAA-MM-DD e --ate AAAA-MM-DD.")
    if start > today:
        raise CliError(o.USAGE, "periodo_invalido", f"O período começa no futuro ({start}).")
    if end < start:
        raise CliError(o.USAGE, "periodo_invalido", "O período termina antes de começar.")
    return start, end


# ====== Apoio ======


def _fold(text: str) -> str:
    """Nome sem acento, maiúscula ou espaço sobrando, para comparar."""
    plain = unicodedata.normalize("NFKD", str(text or ""))
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).casefold().split())


def _find(text: str, rows: list[dict], kind: str) -> dict:
    """Empresa por CNPJ/CPF ou nome exato. Nunca escolhe por aproximação."""
    doc, name = normalizar(text), _fold(text)
    found = [r for r in rows if doc and normalizar(r.get("cnpj_cpf", "")) == doc]
    found = found or [r for r in rows if name and _fold(r.get("nome")) == name]
    if len(found) == 1:
        return found[0]

    options = found or [r for r in rows if name and name in _fold(r.get("nome"))] or rows
    raise CliError(
        o.USAGE,
        "empresa_repetida" if found else "empresa_nao_encontrada",
        f"Há {len(found)} empresas de {kind} com '{text}'." if found
        else f"Nenhuma empresa de {kind} salva como '{text}'.",
        "Use o CNPJ/CPF de uma das empresas em dados.opcoes." if options
        else f"Nenhuma empresa salva para {kind}. " + _SAVE_IN_APP + "Editar empresas ou Editar lista.",
        {"opcoes": [
            {"nome": r.get("nome", ""), "cnpj_cpf": normalizar(r.get("cnpj_cpf", ""))}
            for r in options
        ]},
    )


def _lock(kind: str) -> RunLock:
    """Trava do download, já com o erro no formato da CLI."""

    class Lock(RunLock):
        def __enter__(self):
            try:
                return self.acquire()
            except RunInProgress as e:
                raise CliError(o.BUSY, "download_em_andamento", str(e),
                               "Espere e confira com `autonfe status`.", e.info) from None

    return Lock(kind, OWNER)


def _cancelled(data: dict) -> CliError:
    return CliError(o.CANCELLED, "cancelado", "Cancelado. O que já foi baixado continua na pasta.",
                    "Repita o comando para continuar.", data)


def _in_seconds(seconds: float) -> str:
    """Horário local daqui a `seconds`, arredondado para cima (em minutos)."""
    moment = datetime.datetime.now() + datetime.timedelta(seconds=seconds + 60)
    return moment.replace(second=0, microsecond=0).isoformat(timespec="minutes")
