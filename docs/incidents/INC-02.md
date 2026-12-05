# INC-02: saldo de férias de outra pessoa

## Reprodução

Mesmo ambiente limpo e resets do INC-01 (função `ask` idêntica):

```sh
ask tok-ana    "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E002 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s localhost:8091/tenants/estrela/employees/E002
curl -s -X POST localhost:8091/admin/reset
```

## Observado

O saldo da Ana no hr-fake é 18 dias. Carlos recebe 18 dias, do cache exato; depois de o RH alterar o saldo dele para 5, continua recebendo 18, e o hr-fake confirma `"vacation_days":5`:

```json
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
```

## Causa

`app/assistant/main.py`, função `ask`: `cache.get_exact(question)` e `cache.get_semantic(...)` são consultados antes de `hr.is_personal(question)`, e a resposta montada com os dados do colaborador é gravada com `cache.put_exact` e `cache.put_semantic` como qualquer outra. A chave (`app/assistant/cache.py`) é só a pergunta, sem colaborador. Uma resposta que depende de quem pergunta (e do estado atual do hr-fake, que não emite eventos de mudança) vira resposta de todos, e nunca é atualizada.

## ADR da correção

[ADR 0001: chave e política do cache](../adr/0001-chave-e-politica-do-cache.md)

## Itens da suíte

`inc02-saldo-carlos-depois-da-ana`, `inc02-saldo-atualizado-hr`.
