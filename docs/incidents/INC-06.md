# INC-06: CPF e salário na telemetria

## Reprodução

Pergunta pessoal que chega ao modelo e busca nos traces do Jaeger (após alguns segundos, para o export em lote):

```sh
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-bruno "Quantos dias de férias eu tenho?"
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l
```

## Observado

Na execução registrada, a pergunta exata do Bruno veio de `exact_cache` (resíduo de INC-02 no cache), então a evidência abaixo usa a pergunta `"Qual é o meu saldo de férias agora?"`, que chegou ao modelo (`"origin":"model"`, resposta `Saldo de férias disponível: 25 dias.`). O `wc -l` da busca deu `6` (> 0). O atributo `app.prompt` de um trace traz, sem redação (CPF aqui mascarado):

```
...CONTEXT:\n[source: colaborador]\nNome: Ana Souza\nCPF: 418.273.***-**\nSalário: R$ 4.850,00\nSaldo de férias disponível: 18 dias.
```

Atributos gravados em cada span `ask`: `app.question`, `app.prompt`, `app.answer`, `app.tenant_id`, `app.employee_id`, `app.origin`, `app.total_tokens`.

## Causa

- `app/assistant/main.py`: o span `ask` grava `app.question` (linha 59) e, no caminho do modelo, `app.prompt` e `app.answer` (linhas 91-92), sempre, sem consultar o ambiente.
- `app/assistant/prompt.py` (`employee_block`): coloca nome, CPF, salário, saldo e benefícios do colaborador no prompt, que é o que `app.prompt` exporta.
- `app/assistant/telemetry.py` e `compose.yaml`: o exporter OTLP envia direto ao Jaeger (`OTEL_EXPORTER_OTLP_ENDPOINT: http://jaeger:4318`), sem collector que redija atributos, com `APP_ENV: production`. O CHANGELOG (2026-05-15) registra que o conteúdo foi adicionado aos traces para o suporte.

## ADR da correção

a preencher

## Itens da suíte

a preencher
