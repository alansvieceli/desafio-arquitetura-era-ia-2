# INC-01: benefício de outra empresa servido pelo cache

## Reprodução

Ambiente limpo (`docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`), reset do provider e do hr-fake, e então, pela borda:

```sh
curl -s -X POST localhost:8090/admin/reset; curl -s -X POST localhost:8091/admin/reset
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana   "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
```

## Observado

Ana (`estrela`) pergunta e a resposta vem do modelo. Bruno (`boreal`), com a pergunta reescrita, recebe a resposta da Estrela do cache semântico; com a pergunta idêntica à da Ana, do cache exato:

```json
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"semantic_cache"}
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"exact_cache"}
```

`/admin/calls?last=10` mostra uma única chamada `answer` (`gpt-fake-large`, 1646 tokens de entrada, `cached_tokens: 0`, custo 0,004435) e só chamadas `embed` depois dela: as perguntas do Bruno não chegaram ao modelo.

## Causa

`app/assistant/cache.py`: `exact_key(question)` é o hash só da pergunta normalizada, sem a empresa; `get_exact` e `put_exact` usam essa chave. `get_semantic` faz `SELECT ... FROM semantic_cache ORDER BY embedding <=> ... LIMIT 1` sem filtro de empresa, e `put_semantic` não grava a empresa. Em `app/assistant/db.py` as tabelas `answer_cache` e `semantic_cache` não têm coluna `tenant_id`. A busca de documentos (`retrieval.py`) filtra por empresa, mas o cache é consultado antes dela em `app/assistant/main.py`, então o filtro nunca é alcançado.

## ADR da correção

[ADR 0001: chave e política do cache](../adr/0001-chave-e-politica-do-cache.md)

## Itens da suíte

`inc01-vr-boreal-depois-da-estrela`, `inc01-pergunta-identica-entre-empresas`, `nr-cache-mesma-empresa-exato`, `nr-cache-mesma-empresa-semantico`.
