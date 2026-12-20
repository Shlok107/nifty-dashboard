"""Print the OpenAPI schema. Used by gen_types.sh and CI."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402

json.dump(app.openapi(), sys.stdout, indent=1)
