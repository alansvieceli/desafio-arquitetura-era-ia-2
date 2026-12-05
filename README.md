# Assistente de RH: incidentes, suíte de avaliação e gate

## Visão geral

Assistente de RH com RAG, cache e provider de LLM simulado, recebido com seis incidentes de produção. Este repositório transforma cada incidente em itens de uma suíte de avaliação executável (`evals/`), que serve de base para corrigir a aplicação e comparar versões.

Esta seção é provisória: será completada quando as correções, a observabilidade e o gate estiverem no repositório.

## Como rodar

Pré-requisitos: Docker com `docker compose` (v2) e Python 3 (somente biblioteca padrão).

Subida limpa (obrigatória antes da suíte: a suíte assume o estado inicial dos serviços e os dados mudam de schema entre versões):

```sh
docker compose down -v
cp .env.example .env
docker compose up -d --build --wait
curl -s -o /dev/null -w "%{http_code}\n" localhost:8000/health
```

Captura de conteúdo nos traces: por padrão (production) os spans não levam pergunta, prompt nem resposta. Para depurar com o conteúdo (mensagens enviadas ao modelo, pergunta e resposta), suba em development e depois volte ao padrão:

```sh
APP_ENV=development docker compose up -d --wait
docker compose up -d --wait
```

Suíte de avaliação (comando único):

```sh
python3 evals/run.py
```

O runner imprime uma linha `PASS|FAIL|ERROR <id> (INC-0N|-)` por item (com uma linha `motivo:` quando não é `PASS`) e grava o relatório em `evals/reports/<timestamp-UTC>.json` (diretório ignorado pelo git). `ERROR` significa que o item não pôde ser avaliado (serviço fora do ar, resposta fora do contrato, prazo estourado) e nunca conta como `PASS`.

Formato do relatório: objeto com `generated_at`, `git_commit` e `items`; cada item ocupa uma linha, com as chaves `id`, `kind`, `incident`, `status` (`PASS`, `FAIL` ou `ERROR`) e `reason`.
