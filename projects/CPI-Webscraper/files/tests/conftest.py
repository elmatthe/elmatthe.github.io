from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

def pytest_configure(config):
    if not config.option.basetemp:
        scratch = ROOT / 'files/run-temp'
        scratch.mkdir(parents=True, exist_ok=True)  # Git ignores it, so a new clone has none
        config.option.basetemp = str(scratch / ('pytest-' + uuid.uuid4().hex[:8]))
