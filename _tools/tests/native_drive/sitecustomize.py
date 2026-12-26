"""Read by every Python that a launcher starts while native_programs.py has this folder on PYTHONPATH.
It does nothing except in the program itself (scripts/main.py)."""
import json
import os
import sys

if os.environ.get("NATIVE_DRIVE") and any(a.replace("\\", "/").endswith("scripts/main.py") for a in sys.orig_argv[1:]):
    import drive

    drive.install(json.loads(os.environ["NATIVE_DRIVE"]))
