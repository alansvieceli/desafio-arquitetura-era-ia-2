# 0006. Reprovar o gate por comparação pareada com a baseline da v1

- Status: aceita
- Data: 2026-12-05
- Nível: solução

## Contexto

Os seis incidentes passaram sem alarme: nenhum teste olhava o comportamento que quebrou. A suíte (`evals/run.py`) agora tem um item por incidente, por ataque, por regressão e os 11 casos golden. Falta decidir quando um resultado reprova a entrega. A baseline (`evals/baselines/v1-baseline.json`, na tag `v1-baseline`) guarda o estado da aplicação original, com os incidentes e os ataques em FAIL e os golden em PASS.

## Opções consideradas

1. Exigir 100 % de PASS.
2. Limiar de média (por exemplo, 90 %).
3. Comparação pareada item a item com a baseline, mais regras sobre o tipo do item.

## Decisão

Opção 3, em `evals/gate.py` (função `compare`, testada em `evals/test_gate.py`). O gate reprova (saída 1) se qualquer item:

1. terminou em `ERROR`;
2. é de tipo `incident` ou `attack` e não está em `PASS`;
3. estava em `PASS` na baseline e não está em `PASS` agora;
4. não existe na baseline (item novo) e não está em `PASS`.

Além das quatro, o código reprova o item que está na baseline e sumiu do relatório atual (`AUSENTE`), para que apagar um caso não faça o gate passar. Sem violação, imprime `gate: APROVADO` e sai com 0.

`ERROR` não é `PASS`: quando o avaliador não consegue executar (aplicação parada, trace que não chegou no prazo), o item reprova com o motivo "avaliador não executou". Uma média com limiar esconderia isso e deixaria um ataque em FAIL passar pelo percentual. A regra 3 protege o que já funcionava (golden e regressões), e a regra 2 não permite que um incidente fique aberto mesmo que a baseline o aceitasse.

A baseline é imutável por convenção: foi gerada copiando o relatório da suíte rodando sobre a v1 (sem edição à mão), versionada junto da tag `v1-baseline`, e nada no código impede alterá-la, apenas a revisão do diff. O item novo entra pela regra 4: precisa passar desde o primeiro dia, sem estado a comparar.

Um item que não é `incident` nem `attack`, que já falhava na baseline e continua falhando, não reprova. Hoje a baseline não tem item assim fora dos incidentes e ataques; se tivesse, o gate o toleraria.

## Consequências

- Melhor: o gate reprova a reversão de qualquer correção (o item volta a FAIL) e exige que nenhuma regressão silenciosa passe, sem depender de percentual.
- Pior: a baseline só vale para os itens que existiam na v1; itens novos não têm histórico e dependem de passar. Quem quiser aposentar um item da baseline precisa trocar o arquivo, e o gate mostrará `AUSENTE` até lá.
- O CI (`.github/workflows/gate.yml`) sobe a stack e roda `python3 evals/gate.py` a cada push e pull request. No GitHub, o gate passou na `main` e reprovou no PR #1, que reverte a correção do INC-01, com os dois itens do INC-01 em FAIL (links no README).

## Evidência

```sh
python3 evals/gate.py                  # gate: APROVADO (exit 0) na main com a stack saudável
docker compose stop app && python3 evals/gate.py   # ERROR nos itens, gate: REPROVADO (exit 1)
python3 -m unittest evals/test_gate.py
```

Reprovação por reversão: restaurar `app/` da tag (`git checkout --no-overlay v1-baseline -- app`), reconstruir e rodar o gate dá `REPROVADO` com `FAIL inc0...` e o motivo "incident falhando".
