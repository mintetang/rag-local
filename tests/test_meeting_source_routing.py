"""Focused regression tests for Phase 14.2 meeting-source routing."""
import ast
from pathlib import Path

SOURCE = Path(__file__).parents[1] / "app" / "rag" / "qa.py"
tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
ragqa = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "RAGQA")
method = next(node for node in ragqa.body if isinstance(node, ast.FunctionDef) and node.name == "_find_source")
method.decorator_list = []
namespace = {}
module = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
exec(compile(module, str(SOURCE), "exec"), namespace)
find_source = namespace["_find_source"]

siemens = "西門子數位轉型方案_會議紀錄.pdf"
icx = "ICXmeetingNotes.docx"

# The unrelated English meeting filename must never win merely by appearing first.
assert find_source([icx, siemens], "meeting") == siemens
assert find_source([siemens, icx], "meeting") == siemens

# A generic meeting filename alone is not sufficient evidence of Siemens ownership.
assert find_source([icx], "meeting") is None

# No matching meeting source must result in abstention.
assert find_source(["Siemens_Industrial_AI_Overview.pdf"], "meeting") is None

# Ambiguous equally strong candidates must not be selected arbitrarily.
assert find_source(["Siemens_Meeting_Minutes_A.pdf", "Siemens_Meeting_Minutes_B.pdf"], "meeting") is None

print("PASS: Phase 14.2 meeting-source routing regression tests")
