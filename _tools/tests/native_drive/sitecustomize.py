"""Read by every Python that a launcher starts while native_programs.py has this folder on PYTHONPATH.
It does nothing except in the program itself (scripts/main.py)."""
import json
import os
import sys

# This file hides any other sitecustomize.py. Homebrew's Python has one and finds tkinter with it, so that one runs too.
HERE = os.path.dirname(os.path.abspath(__file__))
for folder in list(sys.path):
    hidden = os.path.join(folder, "sitecustomize.py")
    if os.path.abspath(folder) != HERE and os.path.isfile(hidden):
        with open(hidden, encoding="utf-8") as source:
            exec(compile(source.read(), hidden, "exec"), {"__name__": "sitecustomize", "__file__": hidden})
        break

if os.environ.get("NATIVE_DRIVE") and any(a.replace("\\", "/").endswith("scripts/main.py") for a in sys.orig_argv[1:]):
    import drive

    drive.install(json.loads(os.environ["NATIVE_DRIVE"]))
