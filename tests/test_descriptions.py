import ast
import re
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
DESCRIPTION = re.compile(r" *# GIVEN \S.*\n *# WHEN \S.*\n *# THEN \S.*")


def undescribed(source: str) -> list[str]:
    lines = source.split("\n")
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
            "test_"
        ):
            first = min(item.lineno for item in (node, *node.decorator_list))
            if not DESCRIPTION.fullmatch("\n".join(lines[: first - 1][-3:])):
                names.append(node.name)
    return names


# GIVEN the source of every test file
# WHEN the lines above each test are read
# THEN each test has GIVEN, WHEN and THEN there
def test_every_test_is_described():
    missing = [
        f"{path.relative_to(TESTS.parent)}::{name}"
        for path in sorted(TESTS.rglob("test_*.py"))
        for name in undescribed(path.read_text())
    ]

    assert missing == []


# GIVEN a test function, a decorated one or an async method with the three lines above it
# WHEN the source is checked
# THEN nothing is reported
@pytest.mark.parametrize(
    "source",
    [
        "# GIVEN a\n# WHEN b\n# THEN c\ndef test_x(): ...",
        "# GIVEN a\n# WHEN b\n# THEN c\n@one\n@two(\n    1\n)\ndef test_x(): ...",
        "class TestX:\n    # GIVEN a\n    # WHEN b\n    # THEN c\n    async def test_x(self): ...",
        "def helper(): ...",
    ],
    ids=["function", "decorated", "async-method", "helper"],
)
def test_accepts_a_described_test(source):
    assert undescribed(source) == []


# GIVEN a test whose three lines are absent, incomplete, in another order or in another place
# WHEN the source is checked
# THEN the test is reported by its name
@pytest.mark.parametrize(
    "source",
    [
        "def test_x(): ...",
        "# GIVEN a\n# WHEN b\ndef test_x(): ...",
        "# WHEN b\n# GIVEN a\n# THEN c\ndef test_x(): ...",
        "# GIVEN a\n# WHEN b\n# THEN\ndef test_x(): ...",
        "# GIVEN a\n# WHEN b\n# THEN c\n\ndef test_x(): ...",
        "@one\n# GIVEN a\n# WHEN b\n# THEN c\ndef test_x(): ...",
        'def test_x():\n    """GIVEN a\n    WHEN b\n    THEN c"""',
    ],
    ids=["none", "no-then", "order", "empty-then", "gap", "below-decorator", "docstring"],
)
def test_reports_a_test_without_its_description(source):
    assert undescribed(source) == ["test_x"]
