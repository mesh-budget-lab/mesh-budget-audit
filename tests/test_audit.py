import json
import subprocess
import sys
import unittest
from pathlib import Path
from mesh_budget_audit.audit import analyze

ROOT = Path(__file__).resolve().parents[1]
VERTICES = "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"


def audit(obj, **kwargs):
    return analyze(obj.splitlines(), **kwargs)


class MeshTests(unittest.TestCase):
    def test_quad_and_groups(self):
        r = audit(VERTICES + "o first\ng a b\nf 1 2 3 4", max_vertices=3, max_triangles=1)
        self.assertEqual(r["totals"]["estimated_triangles"],2)
        self.assertEqual(r["totals"]["vertices"],4)
        self.assertEqual(len(r["groups"]),2)
        self.assertEqual(r["groups"][0]["faces"],1)
        self.assertEqual(len(r["budget_warnings"]),8)

    def test_relative_indices_and_attributes(self):
        r = audit(VERTICES + "vt 0 0\nvn 0 0 1\nf -4/-1/-1 -3//1 -2/1/1")
        self.assertEqual(r["totals"]["faces"],1)
        self.assertEqual(r["totals"]["unused_vertices"],1)
        self.assertFalse(r["diagnostics"])

    def test_bad_indices(self):
        r = audit(VERTICES + "f 1 2 0\nf 1 2 20\nf 1 2 -5\nf 1 2 3/7\nf 1 2 3//7\nf 1 2\nf 1 2 3/")
        self.assertEqual(r["totals"]["invalid_faces"],7)
        self.assertEqual(r["totals"]["faces"],0)

    def test_degenerate(self):
        r = audit(VERTICES + "f 1 1 2\nv 0.5 0 0\nf 1 2 5")
        self.assertEqual(r["totals"]["degenerate_faces"],2)
        self.assertEqual(r["totals"]["estimated_triangles"],2)

    def test_continuation_comments(self):
        r = audit(VERTICES + "f 1 2 " + chr(92) + "\n 3 4 # quad")
        self.assertEqual(r["totals"]["faces"],1)

    def test_invalid_args_and_records(self):
        for text in ("v nan 0 0", "v 0 0 0 0", "v 1 2", "vn 0 0", "vt 1 2 3 4"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                audit(text)
        for kwargs in ({"max_vertices":0},{"max_triangles":-1},{"area_tolerance":float("inf")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                audit(VERTICES, **kwargs)

    def test_default_and_repeated_names(self):
        r = audit(VERTICES + "f 1 2 3\no second\ng a\nf 1 3 4\no second\nf 1 2 3")
        self.assertEqual([o["object"] for o in r["objects"]],["default","second"])
        self.assertEqual(r["objects"][1]["faces"],2)


class CLITests(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable,"-m","mesh_budget_audit",*args],
                              cwd=ROOT, text=True,capture_output=True)

    def test_demo_json(self):
        p = self.invoke("examples/demo.obj","--json","--max-vertices","4","--max-triangles","2")
        self.assertEqual(p.returncode,0,p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r["totals"]["declared_vertices"],6)
        self.assertEqual(r["totals"]["estimated_triangles"],4)
        self.assertEqual(r["totals"]["degenerate_faces"],1)
        self.assertEqual(r["totals"]["invalid_faces"],1)
        self.assertEqual(len(r["budget_warnings"]),2)

    def test_error_and_strict_exit(self):
        self.assertEqual(self.invoke("examples/demo.obj","--fail-on-issues").returncode,1)
        self.assertEqual(self.invoke("missing.obj").returncode,2)
        self.assertEqual(self.invoke("examples/demo.obj","--max-vertices","0").returncode,2)


if __name__ == "__main__":
    unittest.main()
