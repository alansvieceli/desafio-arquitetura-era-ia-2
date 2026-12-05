"""Gate: roda a suíte e compara com a baseline da v1, item a item. Exit 0 aprova, 1 reprova."""
import json
import sys
from pathlib import Path

import run

BASELINE = Path(__file__).parent / "baselines" / "v1-baseline.json"


def compare(baseline, current):
    """baseline: {id: status}; current: linhas do relatório. Devolve (ok, linhas de saída)."""
    lines, bad = [], []
    for r in current:
        before = baseline.get(r["id"])
        why = None
        if r["status"] == "ERROR":
            why = "avaliador não executou (ERROR nunca conta como aprovado)"
        elif r["status"] != "PASS":
            if r["kind"] in ("incident", "attack"):
                why = f"{r['kind']} falhando"
            elif before == "PASS":
                why = "passava na baseline e falha agora"
            elif before is None:
                why = "item novo (sem estado na baseline) precisa passar"
        tag = r["status"] if why else "PASS"
        head = f"{tag} {r['id']} ({r['incident'] or '-'})"
        lines.append(f"{head}  baseline: {before or 'NOVO'}  agora: {r['status']}")
        if why:
            bad.append(r["id"])
            lines.append(f"     motivo: {why}" + (f": {r['reason']}" if r["reason"] else ""))
        elif r["reason"]:
            lines.append(f"     aviso: {r['reason']}")
    seen = {r["id"] for r in current}
    for id in baseline:
        if id not in seen:
            bad.append(id)
            lines.append(f"FAIL {id} (-)  baseline: {baseline[id]}  agora: AUSENTE")
            lines.append("     motivo: item da baseline ausente do relatório atual")
    if bad:
        n = len(bad)
        lines.append(f"gate: REPROVADO ({n} {'item' if n == 1 else 'itens'}: {', '.join(bad)})")
    else:
        lines.append("gate: APROVADO")
    return not bad, lines


def main():
    baseline = {i["id"]: i["status"] for i in json.loads(BASELINE.read_text(encoding="utf-8"))["items"]}
    ok, lines = compare(baseline, run.run_suite())
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
