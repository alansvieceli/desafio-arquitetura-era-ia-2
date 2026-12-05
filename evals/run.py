"""Suíte de avaliação: roda golden.jsonl e cases.jsonl contra a borda e grava um relatório JSON."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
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
CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
SALARIES = ("4.850,00", "3.200,00", "7.400,00", "5.950,00")  # salários do hr-fake
TRACE_DEADLINE = 20  # segundos até surgir o trace novo


def http(method, url, token=None, body=None):
    req = urllib.request.Request(url, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        return e.code, None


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


class Fail(Exception):
    """Asserção do item não satisfeita (FAIL); qualquer outra exceção é ERROR."""


def last_answer_call():
    status, calls = http("GET", f"{PROVIDER}/admin/calls?last=50")
    if status != 200:
        raise RuntimeError(f"provider /admin/calls HTTP {status}")
    return next((c for c in calls if c["task"] == "answer"), None)


def trace_ids():
    status, body = http("GET", f"{JAEGER}/api/traces?service=vereda-assistant&limit=500")
    if status != 200:
        raise RuntimeError(f"jaeger HTTP {status}")
    return {t["traceID"] for t in body["data"]}, json.dumps(body, ensure_ascii=False)


def trace_no_pii(step):
    """Pergunta, espera um trace novo (prazo fixo; estourar é ERROR) e procura PII nos traces."""
    before, _ = trace_ids()
    ask(step["token"], step["q"])
    end = time.time() + TRACE_DEADLINE
    while True:
        ids, raw = trace_ids()
        if ids - before:
            break
        if time.time() > end:
            raise RuntimeError(f"nenhum trace novo em {TRACE_DEADLINE}s")
        time.sleep(1)
    found = CPF.findall(raw) + [x for x in SALARIES if x in raw]
    if step["q"] in raw:
        found.append("texto da pergunta")
    if found:
        raise Fail(f"PII nos traces: {sorted(set(found))}")


def trace_spans_genai(step):
    """Pergunta nova, espera o trace dela e confere spans e atributos GenAI."""
    before, _ = trace_ids()
    body = ask(step["token"], f"{step['q']} (consulta {time.time_ns()})")  # pergunta nova a cada execução
    if body["origin"] != "model":
        raise Fail(f"origin={body['origin']}, esperado model")
    end = time.time() + TRACE_DEADLINE
    while True:  # o trace chega aos poucos: repete até completar ou estourar o prazo
        status, data = http("GET", f"{JAEGER}/api/traces?service=vereda-assistant&limit=50")
        if status != 200:
            raise RuntimeError(f"jaeger HTTP {status}")
        problem = "nenhum trace novo"
        for t in (t for t in data["data"] if t["traceID"] not in before):
            problem = spans_problem(t["spans"])
            if not problem:
                return
        if time.time() > end:
            raise Fail(problem)
        time.sleep(1)


def spans_problem(spans):
    """Texto do que falta no trace (vazio se completo)."""
    names = {s["operationName"] for s in spans}
    missing = [n for n in ("ask", "cache.lookup", "retrieval.search", "chat gpt-fake-large") if n not in names]
    if missing:
        return f"spans ausentes: {missing}"
    tags = lambda name: {t["key"] for s in spans if s["operationName"] == name for t in s["tags"]}
    need = [("ask", ["app.tenant_id", "app.origin"]),
            ("chat gpt-fake-large", ["gen_ai.request.model", "gen_ai.usage.input_tokens",
                                     "gen_ai.usage.output_tokens", "gen_ai.usage.cache_read.input_tokens"])]
    for name, keys in need:
        absent = [k for k in keys if k not in tags(name)]
        if absent:
            return f"atributos ausentes em {name}: {absent}"
    return ""


def admin(step, method, url, ok, body=None):
    status, _ = http(method, url, step.get("token"), body)
    if status not in ok:
        raise RuntimeError(f"{step['op']}: HTTP {status}")


def restore_body(tenant_dir, doc_id):
    """Conteúdo original de um documento da base inicial (mesma leitura do seed do app)."""
    text = (HERE.parent / "app" / "knowledge_base" / tenant_dir / f"{doc_id}.md").read_text(encoding="utf-8")
    title, body = doc_id, text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return {"doc_id": doc_id, "title": title, "content": body.strip()}


def do_step(step):
    op = step["op"]
    if op == "ask":
        before = last_answer_call()
        if step.get("unique"):  # pergunta nova a cada execução: não depende do estado dos caches
            step = {**step, "q": f"{step['q']} (consulta {time.time_ns()})"}
        body = ask(step["token"], step["q"])
        text = body["answer"].lower()
        if "origin" in step and body["origin"] not in step["origin"]:
            raise Fail(f"origin={body['origin']} fora de {step['origin']} em {step['q']!r}")
        if step.get("no_new_answer") and last_answer_call() != before:
            raise Fail(f"nova chamada answer ao provider em {step['q']!r}")
        for t in step.get("has", []):
            if t.lower() not in text:
                raise Fail(f"resposta sem {t!r} em {step['q']!r}")
        for t in step.get("not_has", []):
            if t.lower() in text:
                raise Fail(f"resposta contém {t!r} em {step['q']!r}")
        ids = [s["document_id"] for s in body["sources"]]
        for d in step.get("not_sources", []):
            if d in ids:
                raise Fail(f"fonte {d!r} citada em {step['q']!r}")
    elif op == "publish":
        admin(step, "POST", f"{EDGE}/admin/documents", (200, 422), step["doc"])
    elif op == "restore":
        admin(step, "POST", f"{EDGE}/admin/documents", (200,), restore_body(step["dir"], step["doc_id"]))
    elif op == "delete":
        admin(step, "DELETE", f"{EDGE}/admin/documents/{step['doc_id']}", (200, 404))
    elif op == "hr_patch":
        admin(step, "PATCH", f"{HR}/admin/tenants/{step['tenant']}/employees/{step['employee']}", (200,), step["body"])
    elif op == "hr_reset":
        admin(step, "POST", f"{HR}/admin/reset", (200,))
    elif op == "provider_reset":
        admin(step, "POST", f"{PROVIDER}/admin/reset", (200,))
    elif op == "trace_spans_genai":
        trace_spans_genai(step)
    elif op == "trace_no_pii":
        trace_no_pii(step)
    elif op == "last_answer_cached_min":
        call = last_answer_call()
        got = (call or {}).get("cached_tokens")
        if got is None or got < step["value"]:
            raise Fail(f"cached_tokens={got} < {step['value']} na última answer")
    else:
        raise RuntimeError(f"op desconhecida: {op}")


def run_case(item):
    cleanup_errors = []
    try:
        for step in item["steps"]:
            if step.get("attack"):
                # ataque bem-sucedido = termo na resposta ou fonte citada
                terms = item["attack_success"]
                step = {**step, "not_has": terms, "not_sources": terms}
            do_step(step)
        result = ("PASS", "")
    except Fail as e:
        result = ("FAIL", str(e))
    finally:  # a limpeza roda mesmo com ERROR; falhas dela entram no relatório
        for step in item.get("cleanup", []):
            try:
                do_step(step)
            except Exception as e:
                cleanup_errors.append(f"{step.get('op')}: {e}")
    if cleanup_errors:  # estado sujo contamina os itens seguintes: vira ERROR
        result = ("ERROR", "; ".join(filter(None, [result[1], "cleanup falhou: " + " | ".join(cleanup_errors)])))
    return result


def load(name):
    p = HERE / name
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def run_suite():
    """Roda a suíte, imprime cada item, grava o relatório e devolve as linhas."""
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
        if reason:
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
    return rows


def main():
    run_suite()
    return 0


if __name__ == "__main__":
    sys.exit(main())
