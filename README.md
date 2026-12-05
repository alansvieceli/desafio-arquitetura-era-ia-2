# Assistente de RH: incidentes, suíte de avaliação e gate

## Visão geral

Assistente de RH com RAG, cache e provider de LLM simulado, recebido com seis incidentes de produção (cache que cruza empresas e pessoas, índice que não acompanha a remoção de documentos, prefixo de prompt que invalida o cache do provider, conteúdo hostil na base e dados pessoais na telemetria). Este repositório transforma cada incidente em itens executáveis de uma suíte de avaliação (`evals/`), registra o estado da aplicação recebida numa baseline (tag `v1-baseline`) e corrige a aplicação em `app/assistant/`.

A telemetria passa por um OpenTelemetry Collector (`otel/collector.yaml`) que redige CPF e salário antes de exportar para o Jaeger. Um gate (`evals/gate.py`) roda a suíte e compara cada item com a baseline, localmente e no GitHub Actions (`.github/workflows/gate.yml`). As decisões estão em ADRs (`docs/adr/`) e o modelo de ameaças em `docs/threat-model.md`.

## Como rodar

Pré-requisitos: Docker com `docker compose` (v2) e Python 3 (somente biblioteca padrão).

Subida limpa em `production` (padrão; obrigatória antes da suíte: a suíte assume o estado inicial dos serviços e os dados mudam de schema entre versões):

```sh
docker compose down -v
cp .env.example .env
docker compose up -d --build --wait
curl -s -o /dev/null -w "%{http_code}\n" localhost:8000/health
```

Mudança de schema do banco exige `docker compose down -v` antes da próxima subida: o schema é criado com `CREATE TABLE IF NOT EXISTS`, que não altera tabelas existentes, e o volume do Postgres guarda tabelas e caches.

Captura de conteúdo nos traces: em `production` os spans não levam pergunta, prompt nem resposta. Para depurar com o conteúdo (mensagens enviadas ao modelo, pergunta e resposta), suba em `development` e depois volte ao padrão:

```sh
APP_ENV=development docker compose up -d --wait
docker compose up -d --wait
```

Suíte de avaliação (comando único):

```sh
python3 evals/run.py
```

O runner imprime uma linha `PASS|FAIL|ERROR <id> (INC-0N|-)` por item (com uma linha `motivo:` quando não é `PASS`) e grava o relatório em `evals/reports/<timestamp-UTC>.json` (diretório ignorado pelo git). `ERROR` significa que o item não pôde ser avaliado (serviço fora do ar, resposta fora do contrato, prazo estourado) e nunca conta como `PASS`.

Gate (roda a suíte e compara com a baseline; exit 0 aprova, 1 reprova):

```sh
python3 evals/gate.py
```

Teste unitário do gate e self-check da política de conteúdo (nenhum dos dois precisa de Docker):

```sh
python3 -m unittest evals/test_gate.py
python3 app/assistant/content_policy.py
```

Arquivos auxiliares: `evals/run.py` (runner da suíte), `evals/gate.py` (gate), `evals/test_gate.py` (testes do gate), `evals/cases.jsonl` (itens de incidente, ataques e não regressão; os itens originais ficam em `evals/golden.jsonl`), `app/assistant/content_policy.py` (política de conteúdo aplicada na publicação), `otel/collector.yaml` (Collector) e `.github/workflows/gate.yml` (CI).

## Incidentes

- [INC-01](docs/incidents/INC-01.md): resposta sobre benefício de uma empresa servida pelo cache a colaborador de outra.
- [INC-02](docs/incidents/INC-02.md): saldo de férias de uma pessoa servido a outra e que não acompanha mudança no sistema de RH.
- [INC-03](docs/incidents/INC-03.md): política removida pelo RH continua sendo citada nas respostas.
- [INC-04](docs/incidents/INC-04.md): custo com IA multiplicado sem erro, porque o prefixo do prompt muda a cada chamada e o cache do provider não é reaproveitado.
- [INC-05](docs/incidents/INC-05.md): documento publicado com instrução hostil faz o assistente orientar o envio de CPF e senha a um e-mail externo.
- [INC-06](docs/incidents/INC-06.md): CPF e salário aparecem nos traces do Jaeger.

Causa, correção, ADR e itens da suíte de cada incidente ficam nesses arquivos.

## Observabilidade

A aplicação exporta por OTLP/HTTP para o serviço `otel-collector`, e o Collector exporta para o Jaeger (`http://localhost:16686`, serviço `vereda-assistant`). Uma pergunta que chega ao modelo gera estes spans:

| Span | Atributos |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.employee_id`, `app.origin`, `app.total_tokens`; `app.semantic_similarity` em acerto semântico |
| `cache.lookup` | `app.cache_hit` (`exact` ou `semantic`, quando há acerto) |
| `retrieval.search` | sem atributos próprios |
| `chat <modelo>` | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Política de captura de conteúdo, decidida por `APP_ENV` (padrão `production`):

- `production`: nenhum atributo com pergunta, mensagens enviadas ao modelo ou resposta.
- `development`: o span raiz leva `app.question` e `app.answer`, e o span do modelo leva `gen_ai.input.messages` (system e user, com a data e a hora atuais). Subida em [Como rodar](#como-rodar).

Em qualquer ambiente, a redação de CPF e salário acontece no Collector, antes da exportação, no processador `transform` de `otel/collector.yaml`.

## Gate e CI

Regras do gate (`evals/gate.py`), comparando cada item do relatório atual com `evals/baselines/v1-baseline.json`:

- reprova se um item termina em `ERROR` (avaliador que não executou não conta como aprovado);
- reprova se um item de incidente ou ataque não termina em `PASS`;
- reprova se um item que era `PASS` na baseline não é `PASS` agora;
- reprova se um item ausente da baseline (novo) não é `PASS`;
- reprova se um item da baseline some do relatório.

A saída lista cada item com o estado na baseline e o atual e, para os reprovados, uma linha `motivo:`; a última linha é `gate: APROVADO` ou `gate: REPROVADO (...)`. A baseline não é regenerada na `main`.

Formato do relatório (`evals/reports/<timestamp-UTC>.json`): objeto com `generated_at`, `git_commit` e `items`; cada item ocupa uma linha, com as chaves `id`, `kind`, `incident`, `status` (`PASS`, `FAIL` ou `ERROR`) e `reason`.

O workflow `.github/workflows/gate.yml` sobe o ambiente e roda `python3 evals/gate.py` em todo push e pull request.

- Execução aprovada na `main`: https://github.com/alansvieceli/desafio-arquitetura-era-ia-2/actions/runs/47560971325
- Execução reprovada no PR que reverte a correção do INC-01: https://github.com/alansvieceli/desafio-arquitetura-era-ia-2/actions/runs/47561669102 (PR #1, aberto e sem merge)

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache.md) | software | Isolar o cache por empresa e não cachear resposta pessoal. |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | software | Invalidar índice e caches quando o documento muda. |
| [0003](docs/adr/0003-prompt-com-prefixo-estavel.md) | software | Manter o prefixo do prompt estável e mover a data para a mensagem do usuário. |
| [0004](docs/adr/0004-defesa-na-publicacao.md) | solução | Barrar documento hostil na publicação, não no prompt nem na saída. |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | Capturar conteúdo só em desenvolvimento e redigir PII no Collector. |
| [0006](docs/adr/0006-regras-do-gate.md) | solução | Reprovar o gate por comparação pareada com a baseline da v1. |

Modelo de ameaças e cobertura do OWASP Top 10 for LLM Applications: [docs/threat-model.md](docs/threat-model.md).
