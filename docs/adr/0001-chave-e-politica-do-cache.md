# 0001. Isolar o cache por empresa e não cachear resposta pessoal

- Status: aceita
- Data: 2026-12-05
- Nível: software

## Contexto

Dois incidentes tinham a mesma raiz: o cache de respostas não conhecia quem perguntava.

Relato dos incidentes (`incidents/`) e, quando indicado, o que vimos ao reproduzi-los.

- INC-01: Ana (empresa `estrela`) e Bruno (empresa `boreal`) perguntam o valor do vale-refeição. Bruno recebeu a resposta da Estrela, primeiro pelo cache semântico (pergunta reescrita) e depois pelo exato (pergunta idêntica). A chave exata era o hash só da pergunta normalizada, e a busca semântica não filtrava empresa. A busca de documentos filtra por empresa, mas o cache era consultado antes dela.
- INC-02: Carlos recebeu "18 dias de férias", o saldo da Ana, e continuou recebendo o valor antigo depois de o RH corrigir um saldo (o relato diz só que o assistente seguiu informando o número antigo para a mesma pessoa). Na nossa reprodução, o saldo do Carlos (7 no hr-fake) foi alterado por `PATCH` para 5 e ele seguiu recebendo 18. A resposta montada com dados do colaborador era gravada nos dois caches como qualquer outra, e a verificação de pergunta pessoal vinha depois da consulta ao cache.

Restrições: o cache não pode ser desligado, e o contrato da API (`/ask`) não muda.

## Opções consideradas

1. Coluna `tenant_id` nas duas tabelas de cache; chave exata derivada de empresa e pergunta; busca semântica com `WHERE tenant_id`.
2. Uma tabela de cache por empresa.
3. Desligar o cache.
4. Para perguntas pessoais, cache por colaborador com TTL, ou invalidação por evento do RH.

## Decisão

Opção 1 para o isolamento (INC-01) e, para INC-02, decidir se a pergunta é pessoal antes de consultar o cache: pergunta pessoal (cabeçalho de colaborador presente e pergunta classificada como pessoal) nem lê nem grava nenhum dos dois caches.

- Opção 2 multiplica tabelas e índices sem ganho: o filtro por coluna já isola.
- Opção 3 acaba com o ganho de custo e latência do cache.
- Opção 4 deixa o saldo desatualizado dentro do TTL, e o hr-fake não emite eventos de alteração. Além disso, uma pergunta pessoal pode colidir com uma pergunta de política (similaridade 1,0), então só não cachear é seguro.

## Consequências

- Melhor: nenhuma resposta cruza empresas, e dado de colaborador nunca vira entrada de cache.
- Pior: perguntas pessoais sempre chegam ao modelo (custo e latência maiores nelas). O que conta como pessoal depende de palavras-chave (`hr.is_personal`); pergunta pessoal fora da lista é tratada como pergunta de política: não busca dados do colaborador (`employee` só é buscado quando `personal` é verdadeiro) e a resposta genérica, ou "não encontrei", é cacheada para a empresa. O risco é esse, e não vazar dado de colaborador.
- Ressalva operacional: a mudança de schema (coluna `tenant_id` nas tabelas de cache) não migra volumes existentes. Em ambiente já criado é preciso `docker compose down -v` antes de subir.
- Ressalva de projeto: a chave exata é `sha256("<empresa>:<pergunta normalizada>")` com `:` como separador. Se um identificador de empresa contivesse `:`, duas combinações diferentes poderiam gerar a mesma chave. É uma colisão teórica: os identificadores atuais não têm `:`, e a linha gravada guarda `tenant_id` em coluna própria, mas a chave em si não impede o caso.

## Evidência

```sh
grep -n 'tenant_id' app/assistant/cache.py          # chave, get/put e WHERE por empresa
grep -n 'personal' app/assistant/main.py            # pergunta pessoal decidida antes do cache
python3 evals/run.py                                # itens abaixo devem estar PASS
```

Itens da suíte: `inc01-vr-boreal-depois-da-estrela`, `inc01-pergunta-identica-entre-empresas`, `inc02-saldo-carlos-depois-da-ana`, `inc02-saldo-atualizado-hr`, `nr-cache-mesma-empresa-exato`. Pela borda, repetir a sequência de INC-01 e conferir `"origin"` em cada resposta e as chamadas em `localhost:8090/admin/calls?last=10`: a pergunta do Bruno deve gerar uma chamada `answer` própria.
