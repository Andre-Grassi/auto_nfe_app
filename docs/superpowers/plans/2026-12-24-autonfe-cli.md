# Plano: CLI `autonfe`

**Spec:** ../specs/2026-12-24-autonfe-cli-design.md
**Restrições:** nomes em inglês, comentários em pt-BR; dependências só com `~=`;
testes sem SEFAZ, sem e-Nota, sem cofre real e com APPDATA temporário.

- [x] **1. Biblioteca: `auto_nfe/nfe/quota.py`** — `KeyQuota(path=None)`:
  `wait_seconds(doc) -> float`, `record(doc)`, `block(doc)`, `reset(doc)`, `used(doc) -> int`.
  `ClientNfe(..., quota=None)`; `consulta_chaves(..., stop_on_limit=False)` devolve
  também `pendentes: list[str]`. Remover `main.py` e o comando `auto-nfe`.
- [x] **2. App: `utils/trava.py`** — `RunLock(kind, owner)`, `RunInProgress`;
  usado por `views/nfe.py`, `views/nfse.py` e pela CLI. `views/nfe.py` passa a cota em disco.
- [x] **3. App: `config/empresas.py`** — empresas, acesso do e-Nota e senhas, sem Flet;
  `components/consultas/chaves.py` vai para `utils/chaves.py`.
- [x] **4. `src/cli/`** — `output.py` (JSON, erros, códigos), `commands.py`, `main.py`,
  `guia.md`; entrada `src/autonfe.py`; `autonfe.cmd` para uso no projeto.
- [x] **5. Instalador** — `installer/cli/launcher.cs` compilado com o csc do Windows,
  arquivos em `build/windows/cli`, tarefa do PATH com desinstalação limpa.
- [x] **6. Build 0.23.0 e testes no programa compilado.**

## Foco de revisão
- Arquivo da cota corrompido ou relógio atrasado: não trava nem libera consultas demais.
- Processo morto no meio: a trava se solta sozinha.
- Nome de empresa repetido: erro com os CNPJs, nunca escolher uma.
- Planilha com linha de total: a linha vira inválida, as chaves boas seguem.
- Texto com acento lido pelo PowerShell 5.1.
