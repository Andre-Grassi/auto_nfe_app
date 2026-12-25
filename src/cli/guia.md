# autonfe: guia para agentes de IA

Baixa documentos fiscais das empresas que o contador já salvou no app Auto NFe:

- **NF-e** (notas de entrada): XML pela SEFAZ, com o certificado da empresa.
- **NFS-e** (notas de serviço): relatório em PDF e XMLs, pelo portal e-Nota.

## Roteiro

1. `autonfe status`: veja se a empresa está pronta e o que falta.
2. `autonfe empresas`: pegue o CNPJ/CPF. Prefira-o ao nome.
3. Rode o download **sem** `--confirmar`: mostra o plano e não faz nada.
4. Confira empresa, período e quantidade com o que o usuário pediu.
5. Repita com `--confirmar`. Leia `ok`, `erro` e o status de cada item.

```
autonfe nfe baixar --empresa 12345678000195 --chaves chaves.xlsx --confirmar
autonfe nfse baixar --todas --mes 2026-11 --confirmar
```

## Regras

- `nfe baixar --confirmar` registra a **ciência da operação** de cada nota na
  SEFAZ, em nome da empresa. Não pode ser desfeito. Só confirme se o usuário
  pediu o download dessas notas.
- A SEFAZ aceita 20 consultas por hora, por empresa. Na saída 6, espere até
  `dados.retomar_em` e repita **o mesmo comando**: o que já está na pasta não é
  consultado de novo.
- Na saída 4 (acesso recusado), pare. Repetir senha errada pode bloquear o usuário.
- Nunca peça nem escreva senhas. Quem salva senhas é o usuário, no app.
- Não invente nem corrija dígitos de chaves inválidas.
- Um download de NF-e e um de NFS-e por vez, contando os do app aberto.

## Tempo

NF-e leva uns 5 segundos por chave (até 2 minutos para 20). NFS-e leva alguns
minutos e abre uma janela do Chrome, que precisa da sessão do Windows aberta.
Use um limite de tempo de 30 minutos ou mais, ou rode em segundo plano.
Encerrar à força no meio pode deixar o Chrome aberto.

## Saída

O stdout traz um único JSON (este guia e `--help` são texto):

```
{"ok": true, "comando": "nfe baixar", "dados": {...}}
{"ok": false, "comando": "...", "dados": {...}, "erro": {"codigo": "...", "mensagem": "...", "o_que_fazer": "..."}}
```

Mesmo com `ok: false`, `dados` traz o que já foi baixado. `executado: false` quer
dizer que foi só o plano. O stderr traz o progresso, um JSON por linha.

| Saída | Significado | O que fazer |
|---|---|---|
| 0 | deu certo | |
| 1 | falha inesperada | uma nova tentativa, depois avise o usuário |
| 2 | comando errado | leia `erro` e corrija |
| 3 | falta configurar | peça ao usuário para completar no app |
| 4 | e-Nota recusou o acesso | pare e avise o usuário |
| 5 | terminou com pendências | veja `dados.itens` |
| 6 | limite da SEFAZ | repita depois de `dados.retomar_em` |
| 7 | outro download em andamento | espere |
| 130 | cancelado | |

Status de cada item: `baixado`; `ja_baixada` (já estava na pasta); `sem_notas` (a
empresa não teve notas no período); `resumo` (a SEFAZ ainda não liberou o XML
completo, tente em alguns dias); `invalida` (chave digitada errado); `erro`.
