# CLI `autonfe` para agentes de IA

## Intenção
Um agente de IA faz sozinho os downloads do mês, com as empresas já salvas no
app, no computador do desenvolvedor e no do contador. Aprovado em 24/12/2026.

## Comandos
    autonfe status | empresas | guia
    autonfe chaves verificar <arquivo|->
    autonfe nfe baixar --empresa X [--chaves <arquivo|->] [--chave N] [--pasta P] --confirmar
    autonfe nfse baixar (--empresa X | --todas) (--mes AAAA-MM | --de D --ate D)
                        [--tipo relatorio|xml|ambos] [--pasta P] --confirmar

## Regras
- stdout: um único JSON (menos em `guia` e `--help`). Só ASCII (`\u00e7`), para
  o PowerShell 5.1 não estragar acentos em caminhos. Progresso: JSON por linha no stderr.
- Saídas: 0 ok, 1 inesperado, 2 comando errado, 3 falta configurar, 4 acesso
  recusado, 5 terminou com pendências, 6 limite da SEFAZ, 7 ocupado, 130 cancelado.
- Senhas só do Gerenciador de Credenciais; nunca por argumento, nunca na saída nem no log.
- Sem `--confirmar`, só mostra o que faria (`executado: false`).
- Limite de 20 consultas/hora gravado em disco por CNPJ/CPF e dividido com o
  app. No limite, a CLI para e devolve as chaves pendentes e a hora de retomar.
  O app continua esperando sozinho.
- Repetir o mesmo comando é seguro: chave com XML completo na pasta não é consultada de novo.
- Uma NF-e e uma NFS-e por vez, entre app e CLI (são recursos diferentes, e o
  app já permitia as duas juntas).
- Empresa só por CNPJ/CPF ou nome exato (sem acento/maiúscula); nunca por aproximação.

## Abordagens
1. **CLI no projeto do app, reusando o código dele (escolhida).**
2. Estender o `auto-nfe` da biblioteca: não enxerga empresas nem senhas salvas. É removido.
3. Servidor MCP: só alguns agentes usam; pode vir depois, por cima desta CLI.

No instalador vai um lançador pequeno (`cli\autonfe.exe`) que usa o Python 3.12
que o app já traz, em vez de um segundo Python empacotado.
