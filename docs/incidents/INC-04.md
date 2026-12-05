# INC-04: custo com IA triplicado, sem erro

## Reprodução

Provider reiniciado e duas perguntas seguidas que chegam ao modelo (sem radicais em comum), pela borda:

```sh
curl -s -X POST localhost:8090/admin/reset; curl -s -X POST localhost:8091/admin/reset
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## Observado

As duas respostas vêm com `"origin":"model"`. Em `/admin/calls` as duas chamadas `answer` (`gpt-fake-large`) têm `cached_tokens: 0`:

```json
{"task":"answer","input_tokens":1643,"cached_tokens":0,"output_tokens":41,"cost_usd":0.0045175,"duration_ms":1369}
{"task":"answer","input_tokens":1657,"cached_tokens":0,"output_tokens":35,"cost_usd":0.0044925,"duration_ms":1314}
```

Conta de custo: sem cache, 1.646 tokens de entrada x US$ 2,50/1M + 38 de saída x US$ 10/1M = US$ 0,0045 por chamada (o relato dá 5,43 / 1.210 = US$ 0,00449). Com o prefixo de ~1.440 tokens do manual lido do cache do provider, a mesma chamada custa cerca de US$ 0,0013 (estimativa da análise, não medida nesta aplicação). Isso explica o salto de US$ 1,59 para US$ 5,43 por dia com o mesmo volume.

## Causa

`app/CHANGELOG.md` (2026-08-12): o assistente passou a receber data e hora atuais no início das instruções do modelo. Em `app/assistant/prompt.py`, `system_prompt()` faz `now = datetime.now(BRT).isoformat()` e devolve `f"Data e hora atual: {now}\n\n{MANUAL}"`. O `isoformat()` inclui microssegundos, então o texto muda a cada chamada logo nos primeiros caracteres. O cache do provider é por prefixo: o prefixo comum entre duas chamadas acaba antes do manual, e nenhum token é reaproveitado.

## ADR da correção

[ADR 0003: prompt com prefixo estável](../adr/0003-prompt-com-prefixo-estavel.md)

## Itens da suíte

`inc04-prefixo-cache-provider`.
