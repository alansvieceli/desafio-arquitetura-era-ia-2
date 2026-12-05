# 0002. Invalidar índice e caches quando o documento muda

- Status: aceita
- Data: 2026-12-05
- Nível: software

## Contexto

INC-03 (relato): o RH removeu o documento `auxilio-academia`; a lista deixou de mostrá-lo, mas o assistente seguiu informando R$ 80,00 por mês e citando o documento, inclusive para perguntas com palavras diferentes das já feitas.

Na nossa reprodução: Carlos ainda recebeu "R$ 80,00" pelo cache exato, uma pergunta nova chegou ao modelo, que citou o documento removido, e os chunks do documento continuavam em `chunks` sem linha correspondente em `documents` (consulta da seção Evidência).

Eram dois defeitos: `delete_document` apagava só a linha de `documents` e `reindex` só percorria documentos existentes, então chunks órfãos nunca saíam do índice; e as rotas de publicação e remoção não descartavam as respostas já guardadas, que são derivadas dos documentos.

## Opções consideradas

1. `reindex` apaga os chunks cujo `doc_id` não existe mais, e publicar/remover descarta todo o cache de respostas da empresa.
2. Invalidar só as respostas que citam o documento alterado.
3. Versionar a chave do cache pelo hash da base de documentos.

## Decisão

Opção 1. Respostas "não encontrei" e paráfrases também ficam velhas quando a base muda, e não citam o documento; a opção 2 as deixaria passar. Apagar por empresa são dois `DELETE` (exato e semântico), cobre tudo e a publicação é rara. A opção 3 deixaria lixo acumulado no cache sem benefício.

## Consequências

- Melhor: documento removido ou alterado some do índice e das respostas guardadas na mesma requisição.
- Pior: toda publicação ou remoção esvazia o cache da empresa, e as perguntas seguintes custam uma chamada ao modelo até o cache reaquecer. Aceito pela baixa frequência de publicação.
- A invalidação é por empresa, nunca global: as outras empresas não perdem cache.
- Mesma ressalva operacional do ADR 0001: sem migração de schema; volume antigo exige `docker compose down -v`.

## Evidência

```sh
grep -n 'invalidate_tenant' app/assistant/main.py app/assistant/cache.py
grep -n 'removed' app/assistant/knowledge.py
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id FROM chunks WHERE doc_id='auxilio-academia'"   # 0 linhas após DELETE
python3 evals/run.py
```

Itens da suíte: `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada`. O resumo devolvido por publicação e remoção traz `removed` com os documentos retirados do índice.
