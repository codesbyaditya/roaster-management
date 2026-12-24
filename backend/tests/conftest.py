import os
import tempfile
from pathlib import Path

# Isolate pytest runs from the local development SQLite file (backend/rosteriq.db)
_TEST_DB_DIR = tempfile.mkdtemp(prefix="rosteriq_pytest_")
_TEST_DB_PATH = Path(_TEST_DB_DIR) / "test_rosteriq.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH.as_posix()}"
