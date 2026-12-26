import subprocess
import sys
from pathlib import Path

import lumen

SOURCE = Path(lumen.__file__).parent
IMPORT_ALL = (
    "import importlib, sys\n"
    "for name in sys.argv[1:]: importlib.import_module(name)\n"
    "print(*sys.modules)"
)


# GIVEN a new Python process
# WHEN every domain file and the domain exceptions are imported in it
# THEN neither the web framework nor the database library is loaded
def test_the_domain_loads_without_the_framework_and_the_database():
    files = [*SOURCE.glob("*/domain/**/*.py"), SOURCE / "shared" / "errors.py"]
    names = [".".join(file.relative_to(SOURCE.parent).with_suffix("").parts) for file in files]

    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", IMPORT_ALL, *names], capture_output=True, text=True, check=True
    )

    loaded = set(result.stdout.split())
    assert set(names) <= loaded
    assert loaded.isdisjoint({"fastapi", "starlette", "sqlalchemy", "asyncpg", "slowapi"})
