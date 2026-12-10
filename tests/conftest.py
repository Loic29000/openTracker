import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
FIXTURES = Path(__file__).parent / "fixtures"

# Tests check the English texts, whatever the language of the machine
import os  # noqa: E402

os.environ["OPENTRACKER_LANGUAGE"] = "en"
from opentracker.i18n import set_language  # noqa: E402

set_language("en")
