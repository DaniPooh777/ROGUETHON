"""Structural guard for docs/arquitectura.md `path:line` references.

The architecture guide cites concrete source lines; this test fails when a cited
file disappears or a fixed line number slides past the end of its file, so the
guide cannot silently point at nothing.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "arquitectura.md"
REF = re.compile(r"([A-Za-z0-9_/]+\.py):(\d+)")


def test_architecture_doc_line_refs_exist():
    refs = REF.findall(DOC.read_text(encoding="utf-8"))
    assert refs, "docs/arquitectura.md should contain path:line references"

    offenders = []
    for rel_path, line in refs:
        source = ROOT / rel_path
        if not source.is_file():
            offenders.append(f"{rel_path}:{line} (missing file)")
            continue
        total = len(source.read_text(encoding="utf-8").splitlines())
        if not 1 <= int(line) <= total:
            offenders.append(f"{rel_path}:{line} (file has {total} lines)")

    assert offenders == []
