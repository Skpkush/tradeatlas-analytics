"""Point the Power BI ``DataFolder`` parameter at this clone's powerbi/data folder.

Power BI's File.Contents needs an absolute path, so each clone sets its own:
    python -m powerbi.configure_data_folder
"""

from __future__ import annotations

import re
from pathlib import Path

POWERBI_DIR = Path(__file__).resolve().parent
EXPRESSIONS_PATH = POWERBI_DIR / "TradeAtlas.SemanticModel" / "definition" / "expressions.tmdl"
_PATTERN = re.compile(r'^(expression DataFolder = ")[^"]*(")', re.MULTILINE)


def configure_data_folder(
    expressions_path: Path = EXPRESSIONS_PATH,
    data_dir: Path = POWERBI_DIR / "data",
) -> bool:
    """Set DataFolder to ``data_dir``. Returns True if the file changed."""
    original = expressions_path.read_bytes().decode("utf-8")
    updated, count = _PATTERN.subn(lambda m: f"{m[1]}{data_dir}{m[2]}", original)
    if count != 1:
        raise ValueError(f"Expected one DataFolder expression in {expressions_path}, found {count}")
    if updated == original:
        return False
    expressions_path.write_bytes(updated.encode("utf-8"))
    return True


if __name__ == "__main__":
    print("Updated DataFolder" if configure_data_folder() else "DataFolder already correct")
