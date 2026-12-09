"""JSON-RPC regression tests for LSP rename and references by declaration identity."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_args_lsp import Rpc


class LspBindingIdentityTests(unittest.TestCase):
    def test_global_and_parameter_shadowing(self):
        source = (
            "var value = 10\n"
            "\n"
            "action local with (certain value oftype integer) returns integer {\n"
            "    return value\n"
            "}\n"
            "\n"
            "print(value)\n"
            "print(local(3))\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shadow.fdn"
            path.write_text(source, encoding="utf-8")
            rpc = Rpc()
            try:
                rpc.initialize()
                rpc.open(path, source)
                uri = path.as_uri()

                # Rename global `value` at line 0, col 4
                req_id = rpc.send(
                    "textDocument/rename",
                    {
                        "textDocument": {"uri": uri},
                        "position": {"line": 0, "character": 4},
                        "newName": "renamed",
                    },
                    request=True,
                )
                resp = rpc.wait(lambda m: m.get("id") == req_id)
                edits = resp["result"]["changes"][uri]
                self.assertEqual(len(edits), 2)
                self.assertEqual([e["range"]["start"]["line"] for e in edits], [0, 6])

                # References on global `value` with includeDeclaration=false
                req_id = rpc.send(
                    "textDocument/references",
                    {
                        "textDocument": {"uri": uri},
                        "position": {"line": 0, "character": 4},
                        "context": {"includeDeclaration": False},
                    },
                    request=True,
                )
                resp = rpc.wait(lambda m: m.get("id") == req_id)
                refs = resp["result"]
                self.assertEqual(len(refs), 1)
                self.assertEqual(refs[0]["range"]["start"]["line"], 6)

                # References on global `value` with includeDeclaration=true
                req_id = rpc.send(
                    "textDocument/references",
                    {
                        "textDocument": {"uri": uri},
                        "position": {"line": 0, "character": 4},
                        "context": {"includeDeclaration": True},
                    },
                    request=True,
                )
                resp = rpc.wait(lambda m: m.get("id") == req_id)
                refs = resp["result"]
                self.assertEqual(len(refs), 2)
                self.assertEqual([r["range"]["start"]["line"] for r in refs], [0, 6])

                # References on parameter `value` with includeDeclaration=false
                req_id = rpc.send(
                    "textDocument/references",
                    {
                        "textDocument": {"uri": uri},
                        "position": {"line": 2, "character": 27},
                        "context": {"includeDeclaration": False},
                    },
                    request=True,
                )
                resp = rpc.wait(lambda m: m.get("id") == req_id)
                refs = resp["result"]
                self.assertEqual(len(refs), 1)
                self.assertEqual(refs[0]["range"]["start"]["line"], 3)
            finally:
                rpc.process.terminate()

    def test_separate_action_parameters(self):
        source = (
            "action first with (certain x oftype integer) returns integer {\n"
            "    return x\n"
            "}\n"
            "action second with (certain x oftype integer) returns integer {\n"
            "    return x\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "actions.fdn"
            path.write_text(source, encoding="utf-8")
            rpc = Rpc()
            try:
                rpc.initialize()
                rpc.open(path, source)
                uri = path.as_uri()
                req_id = rpc.send(
                    "textDocument/rename",
                    {
                        "textDocument": {"uri": uri},
                        "position": {"line": 0, "character": 27},
                        "newName": "y",
                    },
                    request=True,
                )
                resp = rpc.wait(lambda m: m.get("id") == req_id)
                edits = resp["result"]["changes"][uri]
                self.assertEqual([e["range"]["start"]["line"] for e in edits], [0, 1])
            finally:
                rpc.process.terminate()

    def test_invalid_rename_and_conflict_rejected(self):
        source = "var value = 10\nvar other = 20\nprint(value)\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.fdn"
            path.write_text(source, encoding="utf-8")
            rpc = Rpc()
            try:
                rpc.initialize()
                rpc.open(path, source)
                uri = path.as_uri()
                for bad_name in ("", "return", "bad name", "other"):
                    req_id = rpc.send(
                        "textDocument/rename",
                        {
                            "textDocument": {"uri": uri},
                            "position": {"line": 0, "character": 4},
                            "newName": bad_name,
                        },
                        request=True,
                    )
                    resp = rpc.wait(lambda m: m.get("id") == req_id)
                    self.assertIn("error", resp)
            finally:
                rpc.process.terminate()

    def test_utf16_and_reanalysis(self):
        source = "// Unicode: café\nvar value = 10\nprint(value)\n"
        updated = "// Unicode: café\nvar value = 10\nvar other = value\nprint(value)\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "utf16.fdn"
            path.write_text(source, encoding="utf-8")
            rpc = Rpc()
            try:
                rpc.initialize()
                rpc.open(path, source, version=1)
                uri = path.as_uri()

                rpc.change(path, updated, version=2)
                req_id = rpc.send(
                    "textDocument/references",
                    {
                        "textDocument": {"uri": uri},
                        "position": {"line": 1, "character": 4},
                        "context": {"includeDeclaration": False},
                    },
                    request=True,
                )
                resp = rpc.wait(lambda m: m.get("id") == req_id)
                refs = resp["result"]
                self.assertEqual([r["range"]["start"]["line"] for r in refs], [2, 3])
            finally:
                rpc.process.terminate()


if __name__ == "__main__":
    unittest.main()
