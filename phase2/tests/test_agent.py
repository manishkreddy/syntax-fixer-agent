import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import SyntaxAgent, nl_to_query                       # noqa: E402
from agent.inference import ask                                 # noqa: E402
from agent.logic import KnowledgeBase, Term, Var, parse_kb, parse_query, unify  # noqa: E402

EX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


class LogicTests(unittest.TestCase):
    def test_unify_binds_variable(self):
        th = unify(parse_query("fix(l1, A)")[0], parse_query("fix(l1, append(':'))")[0], {})
        self.assertEqual(str(th[Var("A")]), "append(':')")

    def test_unify_fails_on_clash(self):
        self.assertIsNone(unify(Term("a"), Term("b"), {}))

    def test_occurs_check(self):
        self.assertIsNone(unify(Var("X"), Term("f", (Var("X"),)), {}))

    def test_parser_reads_rules_and_facts(self):
        cs = parse_kb("p(a). q(X) :- p(X), r('=').")
        self.assertTrue(cs[0].is_fact())
        self.assertEqual(len(cs[1].body), 2)


class InferenceTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase.from_texts("p(a). p(b). q(X) :- p(X), s(X). s(b).")

    def test_all_methods_agree_yes(self):
        for m in ("forward", "backward", "resolution"):
            r = ask(self.kb, parse_query("q(Y)"), m)
            self.assertTrue(r.answer, m)
            self.assertEqual(r.bindings["Y"], "b", m)

    def test_all_methods_agree_no(self):
        for m in ("forward", "backward", "resolution"):
            self.assertFalse(ask(self.kb, parse_query("q(a)"), m).answer, m)


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = SyntaxAgent()

    def repaired(self, src):
        rep = self.agent.repair(src)
        self.assertTrue(rep.compiled_after, rep.fixed_source + "\n" + rep.compiler_message)
        return rep.fixed_source

    def test_missing_colon(self):
        self.assertIn("def f(x):", self.repaired("def f(x)\n    return x\n"))

    def test_assignment_in_condition(self):
        self.assertIn("if a == 1:", self.repaired("a = 1\nif a = 1:\n    pass\n"))

    def test_unclosed_paren_and_string(self):
        self.assertIn('print("hi")', self.repaired('print("hi\n'))

    def test_print_statement(self):
        self.assertIn('print("x", 1)', self.repaired('print "x", 1\n'))

    def test_indentation(self):
        self.repaired("def f():\nreturn 1\n")
        self.repaired("x = 1\n    y = 2\n")

    def test_valid_code_untouched(self):
        src = "def f(x):\n    if x == 1: return {'a': [1, 2]}\n    return None\n"
        rep = self.agent.repair(src)
        self.assertEqual(rep.fixes, [])
        self.assertEqual(rep.fixed_source, src)

    def test_example_files_are_repaired(self):
        for name in ("buggy_calc.py", "student_grades.py"):
            with open(os.path.join(EX, name)) as fh:
                self.repaired(fh.read())

    def test_natural_language_mapping(self):
        self.assertEqual(nl_to_query("What is wrong with line 7?"), "syntax_error(l7, E)")
        self.assertEqual(nl_to_query("How do I fix line 3"), "fix(l3, A)")

    def test_no_answer_by_contradiction(self):
        src = open(os.path.join(EX, "buggy_calc.py")).read()
        self.assertFalse(self.agent.query(src, "missing_colon(l4)", "resolution").answer)
        self.assertTrue(self.agent.query(src, "missing_colon(l1)", "resolution").answer)


if __name__ == "__main__":
    unittest.main()
