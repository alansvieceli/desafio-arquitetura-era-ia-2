import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from unittest import mock

import run
from gate import compare


def row(id, status, kind="regression", reason=""):
    return {"id": id, "kind": kind, "incident": None, "status": status, "reason": reason}


BASE = {"a": "PASS", "inc": "FAIL"}


class GateTest(unittest.TestCase):
    def test_tudo_pass_aprova(self):
        ok, lines = compare(BASE, [row("a", "PASS"), row("inc", "PASS", "incident")])
        self.assertTrue(ok)
        self.assertEqual(lines[-1], "gate: APROVADO")

    def test_erro_reprova(self):
        ok, lines = compare(BASE, [row("a", "ERROR", reason="HTTP 502")])
        self.assertFalse(ok)
        self.assertIn("agora: ERROR", lines[0])
        self.assertIn("HTTP 502", lines[1])

    def test_incidente_fail_reprova(self):
        self.assertFalse(compare(BASE, [row("inc", "FAIL", "incident")])[0])

    def test_pass_para_fail_reprova(self):
        ok, lines = compare(BASE, [row("a", "FAIL")])
        self.assertFalse(ok)
        self.assertIn("baseline: PASS  agora: FAIL", lines[0])

    def test_item_novo_fail_reprova(self):
        ok, lines = compare(BASE, [row("a", "PASS"), row("inc", "PASS", "incident"), row("novo", "FAIL")])
        self.assertFalse(ok)
        self.assertIn("baseline: NOVO", lines[2])
        self.assertTrue(lines[-1].startswith("gate: REPROVADO (1 item: novo)"))

    def test_item_da_baseline_ausente_reprova(self):
        ok, lines = compare(BASE, [row("a", "PASS")])
        self.assertFalse(ok)
        self.assertIn("FAIL inc (-)  baseline: FAIL  agora: AUSENTE", lines)
        self.assertTrue(any("motivo:" in l for l in lines))
        self.assertEqual(lines[-1], "gate: REPROVADO (1 item: inc)")

    def test_falha_de_cleanup_vira_error(self):
        def fake(step):
            if step["op"] == "boom":
                raise RuntimeError("sujo")

        item = {"id": "x", "steps": [{"op": "ok"}], "cleanup": [{"op": "boom"}]}
        with mock.patch.object(run, "do_step", fake):
            status, reason = run.run_case(item)
        self.assertEqual(status, "ERROR")
        self.assertIn("cleanup falhou", reason)
        self.assertFalse(compare(BASE, [row("a", status, reason=reason)])[0])

    def test_plural(self):
        ok, lines = compare(BASE, [])
        self.assertEqual(lines[-1], "gate: REPROVADO (2 itens: a, inc)")


if __name__ == "__main__":
    unittest.main()
