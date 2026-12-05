# 0005. Capturar conteúdo só em desenvolvimento e redigir PII no Collector

- Status: aceita
- Data: 2026-12-05
- Nível: corporativa

## Contexto

INC-06: os traces no Jaeger traziam CPF e salário dos colaboradores. O span `ask` gravava `app.question`, `app.prompt` e `app.answer` sempre, e `app.prompt` inclui o bloco do colaborador (nome, CPF, salário, saldo). O CHANGELOG registra que o conteúdo foi colocado nos traces para dar suporte. Na nossa reprodução, uma pergunta pessoal que chegou ao modelo deixou 6 ocorrências de CPF ou salário na busca de traces do Jaeger. Quem acessa o Jaeger passa a ver dado pessoal que não precisa ver, e o relato diz que todo o time de engenharia tem acesso ao Jaeger e que os traces ficam guardados por semanas.

Antes da correção a aplicação exportava direto ao Jaeger, sem componente que olhasse os atributos.

## Opções consideradas

1. Só a aplicação: capturar conteúdo apenas quando `APP_ENV=development`.
2. Só o Collector: capturar sempre e redigir no `transform` do OpenTelemetry Collector.
3. As duas camadas.
4. Remover o conteúdo dos traces de vez.

## Decisão

Opção 3. Em `app/assistant/config.py`, `CAPTURE_CONTENT` é verdadeiro só com `APP_ENV=development`, e `main.py` só grava `app.question`, `app.answer` e `gen_ai.input.messages` (as mensagens enviadas ao modelo, que levam o bloco do colaborador) nesse caso; o atributo `app.prompt` era da v1 e o `main.py` atual não o grava; o `compose.yaml` assume `production` por padrão. Em produção o conteúdo nem sai da aplicação, e o trace segue com spans, tenant, origem e tokens.

A aplicação exporta para o `otel-collector` (`OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318`), que aplica `replace_all_patterns` sobre os atributos de span em `otel/collector.yaml` (CPF vira `[CPF]`, `Salário: R$ valor` vira `Salário: [SALARIO]`) e encaminha ao `jaeger:4317`. A razão das duas camadas: a configuração por ambiente é a primeira defesa, mas depende de uma variável; quem sobe com `APP_ENV=development` para depurar ainda precisa do conteúdo, e é aí que a redação no Collector evita que CPF e salário cheguem ao armazenamento. Verificado em desenvolvimento: o trace traz `Data e hora atual` e nenhuma ocorrência de CPF ou salário. A opção 4 tira do suporte a ferramenta que o motivou. A opção 2 sozinha mantém dado pessoal circulando até o Collector em produção.

O `otel-collector` (imagem `otel/opentelemetry-collector-contrib:0.130.0`) é o único serviço novo do compose; a stack passa a ter 7 serviços. O Jaeger não mudou.

## Consequências

- Melhor: nos traces de produção não há texto da pergunta, prompt nem resposta; em desenvolvimento há conteúdo, mas sem CPF e salário.
- Pior, limites medidos ou lidos na configuração:
  - O CPF só é reconhecido no formato com pontuação (`000.000.000-00`); sem pontos ou traço não é redigido. O item da suíte (`inc06-telemetria-sem-pii`) usa o mesmo reconhecimento, então tem o mesmo ponto cego.
  - A redação de salário só reconhece o padrão `Salário: R$ valor`; outro formato de valor ou outro rótulo passa.
  - Em desenvolvimento a pergunta e o texto do prompt continuam nos traces (nome do colaborador, por exemplo), só CPF e salário são mascarados.
  - A redação atua nos atributos dos spans; não verificamos eventos nem atributos de recurso.
  - O Collector está com `error_mode: ignore`: se uma instrução falhar, o span segue sem ela, em vez de derrubar o pipeline.
- A aplicação grava o atributo `app.cache_hit` (`exact` ou `semantic`) no span `cache.lookup`. Ele não é pedido pelo contrato dos spans; foi mantido porque mostra a origem do acerto e não carrega dado pessoal.
- Operar: o Jaeger recebe traces com alguns segundos de atraso (export em lote), e a suíte espera um trace novo até um prazo fixo.

## Evidência

```sh
grep -n 'CAPTURE_CONTENT' app/assistant/config.py app/assistant/main.py
grep -n 'replace_all_patterns' otel/collector.yaml
docker compose config --services | sort                  # 7 serviços, incluindo otel-collector
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l   # 0
```

Itens da suíte: `inc06-telemetria-sem-pii` (sem CPF, salário nem texto da pergunta nos traces) e `obs-trace-spans-genai` (spans e atributos `gen_ai.*` seguem presentes). Na baseline da v1, `inc06-telemetria-sem-pii` está em FAIL.
