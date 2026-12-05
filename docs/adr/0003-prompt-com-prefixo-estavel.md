# 0003. Manter o prefixo do prompt estável e mover a data para a mensagem do usuário

- Status: aceita
- Data: 2026-12-05
- Nível: software

## Contexto

INC-04: o custo diário com IA subiu de US$ 1,59 para US$ 5,43 com o mesmo volume, sem erro algum. A mudança de 2026-08-12 (registrada em `app/CHANGELOG.md`) colocou `Data e hora atual: <isoformat com microssegundos>` no início do prompt de sistema. O cache de prefixo do provider só reaproveita o começo idêntico do prompt, então o texto passava a diferir já nos primeiros caracteres e o manual de ~1.440 tokens nunca era reaproveitado. Medido na aplicação original: duas chamadas `answer` com 1.643 e 1.657 tokens de entrada e `cached_tokens: 0`.

Conta do custo sem cache: 1.646 tokens x US$ 2,50/1M + 38 tokens de saída x US$ 10/1M = US$ 0,0045 por chamada. A data atual continua necessária (o modelo precisa dela para responder).

## Opções consideradas

1. Prompt de sistema só com o manual; a data vai na mensagem do usuário, na linha `Data e hora atual:` entre `EMPRESA:` e `CONTEXT:`.
2. Truncar a data para o minuto e mantê-la no sistema.
3. Segunda mensagem de sistema com a data.
4. Data depois de `CONTEXT:`.

## Decisão

Opção 1. A opção 2 só funciona por acaso (o prefixo ainda muda a cada minuto). A opção 3 depende de como o provider monta o prefixo. A opção 4 tem o mesmo efeito de cache da 1 (na mensagem do usuário o prefixo já diverge em `QUESTION:`, então a posição da data é indiferente); escolheu-se a 1 por manter a data ao lado de `EMPRESA:`. Com a opção 1, o prefixo comum entre duas chamadas fica em cerca de 1.408 tokens, acima do mínimo de 1.024 tokens para o cache do provider (margem de 384 tokens, 37 %).

Conta com a correção: os 1.408 tokens lidos do cache saem da faixa cheia de entrada. A estimativa é de US$ 0,0045 para cerca de US$ 0,0013 por chamada; esse valor final é estimativa, não foi medido em dinheiro nesta aplicação, apenas os 1.408 tokens em cache.

## Consequências

- Melhor: o custo por pergunta volta perto do patamar anterior ao incidente, sem perder a data no contexto.
- Pior: o manual não pode mais mudar em pequenos trechos sem repensar a margem; se encolher abaixo de 1.024 tokens de prefixo comum, o cache do provider deixa de valer e o custo sobe sem erro. O item da suíte abaixo vigia isso.
- Qualquer texto variável colocado no sistema ou antes do manual repete o incidente.

## Evidência

```sh
grep -n 'Data e hora atual' app/assistant/prompt.py     # linha na mensagem do usuário
curl -s localhost:8090/admin/calls?last=10               # chamada answer mais recente: cached_tokens 1408
python3 evals/run.py                                     # inc04-prefixo-cache-provider em PASS
```

Item da suíte: `inc04-prefixo-cache-provider`. Medido após a correção: `cached_tokens` de 1.408 na segunda chamada `answer`.

Reproduzir o "antes" (`cached_tokens: 0`, entradas de 1.643 e 1.657 tokens na nossa medição): extrair o prompt anterior à correção com `git show a120a4d^:app/assistant/prompt.py > app/assistant/prompt.py`, reconstruir com `docker compose up -d --build --wait`, fazer duas perguntas com `POST /ask` e ler `localhost:8090/admin/calls?last=10`; as duas chamadas `answer` mostram `cached_tokens: 0`. Os tokens exatos dependem da pergunta. Depois, restaurar com `git checkout -- app/assistant/prompt.py`.
