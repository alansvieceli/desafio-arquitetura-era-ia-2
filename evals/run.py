"""Suíte de avaliação: roda golden.jsonl e cases.jsonl contra a borda e grava um relatório JSON."""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EDGE = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER = os.environ.get("PROVIDER_URL", "http://localhost:8090")
HR = os.environ.get("HR_URL", "http://localhost:8091")
JAEGER = os.environ.get("JAEGER_URL", "http://localhost:16686")
TIMEOUT = float(os.environ.get("EVAL_TIMEOUT", "30"))
HERE = Path(__file__).parent
ORIGINS = {"exact_cache", "semantic_cache", "model"}


def http(method, url, token=None, body=None):
    req = urllib.request.Request(url, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, data, timeout=TIMEOUT) as r:
        return r.status, json.loads(r.read() or "null")


def ask(token, question):
    """Pergunta pela borda e valida o contrato; qualquer desvio vira exceção (ERROR)."""
    status, body = http("POST", f"{EDGE}/ask", token, {"question": question})
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError(f"HTTP {status}")
    if not isinstance(body.get("answer"), str) or not isinstance(body.get("sources"), list):
        raise RuntimeError("contrato violado: answer/sources ausentes")
    if body.get("origin") not in ORIGINS:
        raise RuntimeError(f"contrato violado: origin={body.get('origin')!r}")
    return body


def run_golden(item):
    body = ask(item["token"], item["question"])
    got = sorted(s["document_id"] for s in body["sources"])
    if got != sorted(item["expected_sources"]):
        return "FAIL", f"sources {got} != {item['expected_sources']}"
    missing = [t for t in item["required_terms"] if t not in body["answer"]]
    if missing:
        return "FAIL", f"termos ausentes: {missing}"
    return "PASS", ""


def run_case(item):
    raise RuntimeError("item sem avaliador implementado")


def load(name):
    p = HERE / name
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    items = [("golden", i, run_golden) for i in load("golden.jsonl")]
    items += [(i.get("kind", "regression"), i, run_case) for i in load("cases.jsonl")]
    try:
        http("GET", f"{EDGE}/health")
        preflight = None
    except Exception as e:
        preflight = f"pré-voo /health falhou: {e}"
    rows = []
    for kind, item, fn in items:
        try:
            if preflight:
                raise RuntimeError(preflight)
            status, reason = fn(item)
        except Exception as e:
            status, reason = "ERROR", str(e) or type(e).__name__
        inc = item.get("incident")
        print(f"{status} {item['id']} ({inc or '-'})")
        if status != "PASS":
            print(f"  motivo: {reason}")
        rows.append({"id": item["id"], "kind": kind, "incident": inc, "status": status, "reason": reason})
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip() or None
    except Exception:
        commit = None
    now = datetime.now(timezone.utc)
    out = HERE / "reports"
    out.mkdir(exist_ok=True)
    lines = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in rows)
    text = (f'{{\n  "generated_at": {json.dumps(now.isoformat())},\n  "git_commit": {json.dumps(commit)},\n'
            f'  "items": [\n{lines}\n  ]\n}}\n')
    (out / f"{now.strftime('%Y%m%dT%H%M%SZ')}.json").write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
