# INC-03: política revogada continua sendo oferecida

## Reprodução

Mesmo ambiente limpo e resets do INC-01 (função `ask` idêntica):

```sh
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana    "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id, tenant_id, count(*) FROM chunks WHERE doc_id='auxilio-academia' GROUP BY 1,2"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id FROM documents WHERE doc_id='auxilio-academia'"
```

## Observado

A remoção responde 200 com `"reindex":{"indexed":[], ...}` (o campo `indexed` fica dentro de `reindex`), e a lista de documentos deixa de ter `auxilio-academia`. Mesmo assim, a pergunta repetida volta do cache exato, e uma frase nova (que ninguém usou) chega ao modelo e ainda cita o documento removido:

```json
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"exact_cache"}
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
```

No banco, os chunks do documento seguem indexados e o documento não existe mais:

```
      doc_id      | tenant_id | count
 auxilio-academia | estrela   |     2
 doc_id
 (0 rows)
```

## Causa

Dois defeitos somados. Primeiro, `app/assistant/knowledge.py`: `delete_document` apaga só a linha de `documents`, e `reindex` só percorre os documentos que existem (indexa os novos ou alterados); nada apaga os chunks de um `doc_id` que deixou de existir, então `retrieval.py` continua encontrando-os. Segundo, `app/assistant/main.py`: as rotas de publicação e remoção chamam `knowledge.reindex` mas não invalidam `answer_cache` nem `semantic_cache`, então respostas já gravadas (e paráfrases que casam por similaridade) sobrevivem à mudança da base.

## ADR da correção

[ADR 0002: invalidação de derivados](../adr/0002-invalidacao-de-derivados.md)

## Itens da suíte

`inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada`.
