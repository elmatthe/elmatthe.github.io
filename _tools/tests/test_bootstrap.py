"""Tests for the shared desktop bootstrap (scripts/bootstrap.py in each tool).

Fast tests mock the operating system to cover Windows/macOS branches. Tests marked
`e2e` really run the bootstrap on this machine: they create a .venv in a temporary
copy of each tool, install the pinned packages (network required) and exercise the
repair paths. Run everything with:

    python -m pytest _tools/tests/test_bootstrap.py -q            # fast + e2e
    python -m pytest _tools/tests/test_bootstrap.py -q -m "not e2e"  # fast only

The e2e tests need a Python 3.11-3.14 with tkinter on PATH. Windows and macOS
provisioning (winget / Homebrew) cannot be executed here; those branches are
covered by the mocked tests and remain manual platform checks. test_launcher_repair.py
runs the launchers themselves on a small synthetic tool, without a network.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tomllib
from pathlib import Path, PurePosixPath, PureWindowsPath  # the pure ones for "another system": Python 3.11 makes no real path of one
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPECS = tomllib.loads((ROOT / "_tools" / "bootstrap" / "projects.toml").read_text(encoding="utf-8"))
TOOLS = {key: ROOT / spec["dir"] for key, spec in SPECS.items()}
IGNORE = shutil.ignore_patterns(".venv", "__pycache__", "files", ".pytest_cache")


def load(path: Path):
    spec = importlib.util.spec_from_file_location(f"bootstrap_{abs(hash(path))}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses need the module registered
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def copy_tool(key: str, dest: Path) -> Path:
    target = dest / TOOLS[key].name
    shutil.copytree(TOOLS[key], target, ignore=IGNORE)
    return target


# ---------------------------------------------------------------- rendering
def test_rendered_files_are_current():
    result = subprocess.run([sys.executable, str(ROOT / "_tools" / "bootstrap" / "render.py"), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("key", sorted(TOOLS))
def test_launcher_files(key):
    slug = SPECS[key]["slug"]
    bat = (TOOLS[key] / f"Setup_and_Run-{slug}.bat").read_bytes()
    command = TOOLS[key] / f"Setup_and_Run-{slug}.command"
    assert b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b""), "the .bat must use CRLF only"
    assert bat.isascii(), "the .bat must be plain ASCII for cmd.exe"
    text = bat.decode()
    labels = {line[1:].split()[0].lower() for line in text.splitlines() if line.startswith(":") and not line.startswith("::")}
    import re
    targets = {t.lower() for t in re.findall(r"(?:goto|call)\s+:?([A-Za-z_]+)", text) if t.lower() != "eof"}
    assert targets <= labels, f"undefined labels: {targets - labels}"
    body = command.read_bytes()
    assert b"\r" not in body and body.startswith(b"#!/bin/bash")
    if os.name != "nt":
        assert command.stat().st_mode & stat.S_IXUSR
    # On Windows, a bare "bash" can start the WSL launcher, which cannot read this path.
    bash = shutil.which("bash")
    if bash and not any(part in bash.lower() for part in ("system32", "windowsapps")):
        assert subprocess.run([bash, "-n", str(command)]).returncode == 0
    config = tomllib.loads((TOOLS[key] / "config.toml").read_text(encoding="utf-8"))
    assert config["python"] == {"minimum_version": "3.11", "maximum_version_exclusive": "3.15"}
    assert (TOOLS[key] / config["execution"]["entry_point"]).is_file()


@pytest.mark.parametrize("key", sorted(TOOLS))
def test_requirements_are_exact_pins_without_test_tools(key):
    module = load(TOOLS[key] / "scripts" / "bootstrap.py")
    pins = module.requirement_pins()
    assert pins and "pytest" not in {k.lower() for k in pins}


# ---------------------------------------------------------------- mocked behaviour
@pytest.fixture
def boot(tmp_path):
    root = copy_tool("monte-carlo", tmp_path)
    return load(root / "scripts" / "bootstrap.py"), root


def test_runtime_bounds_and_entry_point(boot):
    module, root = boot
    assert module.runtime_bounds(module.read_config()) == ((3, 11), (3, 15))
    with pytest.raises(module.BootstrapError):
        module.runtime_bounds({"python": {"minimum_version": "3.14", "maximum_version_exclusive": "3.11"}})
    with pytest.raises(module.BootstrapError, match="outside"):
        module.entry_point({"execution": {"entry_point": "../../etc/passwd"}})
    assert module.entry_point(module.read_config()) == (root / "scripts" / "main.py").resolve()


def test_requirement_pins_rejects_loose_specifiers(boot):
    module, root = boot
    (root / "scripts" / "requirements.txt").write_text("numpy>=2\n")
    with pytest.raises(module.BootstrapError, match="exact pin"):
        module.requirement_pins()


@pytest.mark.parametrize("payload,accepted", [
    ({"exe": "C:/Python313/python.exe", "v": [3, 13, 1], "level": "final", "missing": [], "venv": False}, True),
    ({"exe": "C:/Python313/python.exe", "v": [3, 15, 0], "level": "final", "missing": [], "venv": False}, False),
    ({"exe": "C:/Python313/python.exe", "v": [3, 10, 9], "level": "final", "missing": [], "venv": False}, False),
    ({"exe": "C:/Python314/python.exe", "v": [3, 14, 0], "level": "candidate", "missing": [], "venv": False}, False),
    ({"exe": "C:/Users/x/AppData/Local/Microsoft/WindowsApps/python.exe", "v": [3, 12, 0], "level": "final", "missing": [], "venv": False}, False),
    ({"exe": "/opt/homebrew/bin/python3.13", "v": [3, 13, 0], "level": "final", "missing": ["tkinter"], "venv": False}, True),
    ({"exe": "/tmp/x/.venv/bin/python", "v": [3, 12, 0], "level": "final", "missing": [], "venv": True}, False),
])
def test_probe_python_filters(boot, monkeypatch, payload, accepted):
    module, _ = boot
    monkeypatch.setattr(module, "run_bounded", lambda *a, **k: SimpleNamespace(returncode=0, stdout=json.dumps(payload)))
    candidate = module.probe_python("python", (), (3, 11), (3, 15), modules=("tkinter",))
    assert (candidate is not None) == accepted
    if candidate is not None and payload["missing"]:
        assert not candidate.usable


def test_windows_install_is_user_scope_without_path_changes(boot, monkeypatch):
    module, _ = boot
    calls = []
    monkeypatch.setattr(module.os, "name", "nt")
    monkeypatch.setattr(module.shutil, "which", lambda name: "C:/winget.exe" if name == "winget" else None)
    monkeypatch.setattr(module, "ask_yes_no", lambda q: True)
    monkeypatch.setattr(module, "run_visible", lambda args: calls.append([str(a) for a in args]) or 0)
    assert module.offer_python_install([]) is True
    args = calls[0]
    assert args[:4] == ["C:/winget.exe", "install", "--id", "Python.Python.3.13"]
    assert "--scope" in args and args[args.index("--scope") + 1] == "user"
    override = args[args.index("--override") + 1]
    assert "InstallAllUsers=0" in override and "PrependPath=0" in override


def test_windows_install_declined_or_no_winget(boot, monkeypatch):
    module, _ = boot
    monkeypatch.setattr(module.os, "name", "nt")
    monkeypatch.setattr(module.shutil, "which", lambda name: None)
    assert module.offer_python_install([]) is False
    monkeypatch.setattr(module.shutil, "which", lambda name: "C:/winget.exe")
    monkeypatch.setattr(module, "ask_yes_no", lambda q: False)
    monkeypatch.setattr(module, "run_visible", lambda args: pytest.fail("must not install without consent"))
    assert module.offer_python_install([]) is False


def test_macos_offers_python_tk_for_homebrew_python_without_tkinter(boot, monkeypatch):
    module, _ = boot
    calls = []
    monkeypatch.setattr(module.os, "name", "posix")
    monkeypatch.setattr(module.sys, "platform", "darwin")
    monkeypatch.setattr(module, "brew", lambda: "/opt/homebrew/bin/brew")
    monkeypatch.setattr(module, "ask_yes_no", lambda q: True)
    monkeypatch.setattr(module, "run_visible", lambda args: calls.append([str(a) for a in args]) or 0)
    lacking = module.PythonCandidate(PurePosixPath("/opt/homebrew/bin/python3.12"), (), (3, 12, 7), ("tkinter",))
    assert module.offer_python_install([lacking]) is True
    assert calls[0] == ["/opt/homebrew/bin/brew", "install", "python-tk@3.12"]
    calls.clear()
    assert module.offer_python_install([]) is True
    assert calls[0] == ["/opt/homebrew/bin/brew", "install", "python@3.13", "python-tk@3.13"]


def test_no_python_gives_actionable_error(boot, monkeypatch):
    module, _ = boot
    monkeypatch.setattr(module, "discover_pythons", lambda lo, hi: [])
    monkeypatch.setattr(module, "offer_python_install", lambda unusable: False)
    with pytest.raises(module.BootstrapError, match="No compatible Python 3.11-3.14 with tkinter"):
        module.ensure_base_python((3, 11), (3, 15))


def test_refuses_to_rebuild_from_inside_venv(boot, monkeypatch):
    module, _ = boot
    monkeypatch.setattr(module, "running_from_venv", lambda: True)
    with pytest.raises(module.BootstrapError, match="cannot rebuild"):
        module.rebuild_venv(module.PythonCandidate(Path(sys.executable), (), (3, 12, 0)))


def test_failed_rebuild_restores_previous_venv(boot, monkeypatch):
    module, root = boot
    (root / ".venv").mkdir()
    (root / ".venv" / "keep.txt").write_text("old")
    monkeypatch.setattr(module, "run_visible", lambda args: 1)
    with pytest.raises(module.BootstrapError, match="could not create"):
        module.rebuild_venv(module.PythonCandidate(Path(sys.executable), (), (3, 12, 0)))
    assert (root / ".venv" / "keep.txt").read_text() == "old"
    assert not list((root / "files" / "temp" / "bootstrap").glob("venv-backup-*"))


def test_venv_check_is_read_only(boot):
    module, root = boot
    assert module.main(["--venv-check"]) == module.EXIT_VENV_UNHEALTHY
    assert not (root / "files").exists() and not (root / ".venv").exists()


def test_launch_only_refuses_unhealthy_environment(boot):
    module, _ = boot
    assert module.main(["--launch-only"]) == module.EXIT_SETUP_FAILED


def test_venv_check_says_what_it_found(boot, capsys, monkeypatch):
    module, _ = boot
    module.main(["--venv-check"])
    assert "needs repair" in capsys.readouterr().out
    monkeypatch.setattr(module, "fast_health_check", lambda: (True, "healthy"))
    assert module.main(["--venv-check"]) == 0 and "is healthy" in capsys.readouterr().out


# ---------------------------------------------------------------- folders Windows or Python cannot use
def test_the_longest_folder_path_is_the_one_every_file_still_fits_below(boot, monkeypatch):
    module, _ = boot
    monkeypatch.setattr(module.os, "name", "nt")
    room = 259 - 1 - module.LONGEST_INSTALLED_PATH
    for length, too_long in ((room, False), (room + 1, True), (230, True)):
        monkeypatch.setattr(module, "REPO_ROOT", PureWindowsPath("C" * (length - 5) + "/tool"))
        problem = module.path_problem()
        assert bool(problem) == too_long, length
        if too_long:
            assert f"{length} characters" in problem and f"at most {room}" in problem and "C:\\Tools\\tool" in problem
    monkeypatch.setattr(module.os, "name", "posix")
    assert module.path_problem() == "", "macOS has no such limit"


def test_a_path_that_is_too_long_stops_before_any_download(boot, monkeypatch, capsys):
    module, root = boot
    monkeypatch.setattr(module, "path_problem", lambda: "The path of this folder is too long: 230 characters.")
    monkeypatch.setattr(module, "long_paths_work", lambda: False)
    monkeypatch.setattr(module, "ensure_base_python", lambda *a: pytest.fail("nothing may be set up"))
    assert module.main(["--setup-only"]) == module.EXIT_SETUP_FAILED
    out = capsys.readouterr().out
    assert "230 characters" in out and not (root / ".venv").exists()
    assert "230 characters" in (root / "files" / "test-logs" / "setup-and-run-latest.log").read_text(encoding="utf-8"), "the log holds the error too"


def test_libraries_that_do_not_load_from_a_long_path_are_explained(boot, monkeypatch, capsys):
    """Long paths enabled: the files can be written, but Windows does not load some libraries from there."""
    module, root = boot
    monkeypatch.setattr(module, "path_problem", lambda: "The path of this folder is too long: 230 characters.")
    monkeypatch.setattr(module, "venv_version", lambda *a: (3, 13, 0))
    monkeypatch.setattr(module, "pip_works", lambda: True)
    monkeypatch.setattr(module, "dependencies_proven", lambda: (False, "import matplotlib failed: ImportError"))
    calls = []
    monkeypatch.setattr(module, "run_visible", lambda args: calls.append([str(a) for a in args]) or 0)
    assert module.main(["--setup-only"]) == module.EXIT_SETUP_FAILED
    out = capsys.readouterr().out
    assert "230 characters" in out and "import matplotlib failed" in out
    assert not any("venv" in call for call in calls), "a new environment in the same folder cannot help"


def test_long_paths_are_tried_and_leave_nothing_behind(boot):
    module, root = boot
    assert module.long_paths_work() is True, "this folder is short enough"
    assert list((root / "files" / "temp" / "bootstrap").iterdir()) == []


def test_a_folder_that_cannot_be_written_to(boot, monkeypatch, capsys):
    module, root = boot
    (root / "files").write_text("in the way", encoding="utf-8")  # the log folder cannot be created
    assert module.main(["--setup-only"]) == module.EXIT_SETUP_FAILED
    out = capsys.readouterr().out
    assert "cannot be written to" in out and "such as Documents" in out and "log" not in out.lower().replace("such as", ""), "no log exists, so none is named"
    # A healthy copy there still runs.
    monkeypatch.setattr(module, "fast_health_check", lambda: (True, "healthy"))
    monkeypatch.setattr(module, "launch", lambda config: 0)
    assert module.main(["--launch-only"]) == 0


# ---------------------------------------------------------------- rebuilding keeps what worked
def test_a_failed_rebuild_puts_the_working_environment_back(boot, monkeypatch):
    """--repair-venv without an internet connection must not cost the user a working program."""
    module, root = boot
    (root / ".venv").mkdir()
    (root / ".venv" / "keep.txt").write_text("old", encoding="utf-8")
    monkeypatch.setattr(module, "ensure_base_python", lambda *a: module.PythonCandidate(Path(sys.executable), (), (3, 12, 0)))
    monkeypatch.setattr(module, "pip_works", lambda: True)

    def steps(args):
        if "venv" in [str(a) for a in args]:
            module.VENV_PYTHON.parent.mkdir(parents=True)
            module.VENV_PYTHON.write_bytes(b"")
            return 0
        return 1  # pip cannot download

    monkeypatch.setattr(module, "run_visible", steps)
    with pytest.raises(module.BootstrapError, match="internet connection"):
        module.build_environment((3, 11), (3, 15))
    assert (root / ".venv" / "keep.txt").read_text(encoding="utf-8") == "old"
    assert not list((root / "files" / "temp" / "bootstrap").glob("venv-backup-*"))


def test_exit_codes_are_passed_on_as_each_system_reports_them(boot, monkeypatch):
    module, _ = boot
    monkeypatch.setattr(module.os, "name", "nt")
    assert [module.exit_code(c) for c in (0, 2, 7, 0xC0000005)] == [0, 2, 7, -1073741819]
    monkeypatch.setattr(module.os, "name", "posix")
    assert [module.exit_code(c) for c in (0, 2, -11, -2)] == [0, 2, 139, 130]
    assert module.EXIT_CANCELLED == 130


# ---------------------------------------------------------------- real end-to-end runs
def host_python() -> str | None:
    for name in ("python3.13", "python3.12", "python3.11", "python3.14", "python3", "python"):
        exe = shutil.which(name)
        if exe and subprocess.run([exe, "-c", "import tkinter, venv, ensurepip, sys; assert (3,11) <= sys.version_info[:2] < (3,15)"],
                                  capture_output=True).returncode == 0:
            return exe
    return None


HOST = host_python()
e2e = pytest.mark.skipif(HOST is None, reason="needs a Python 3.11-3.14 with tkinter on PATH")


def run(args, cwd, env_extra=None, timeout=900):
    env = {**os.environ, "AI_BOOTSTRAP_TEST_MODE": "1", **(env_extra or {})}
    return subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)


def venv_py(root: Path) -> Path:
    return root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def site_packages(root: Path) -> Path:
    return next((root / ".venv").glob("lib/python3.*/site-packages")) if os.name != "nt" else root / ".venv" / "Lib" / "site-packages"


def launcher(root: Path, key: str) -> list:
    if os.name == "nt":
        return ["cmd", "/c", root / f"Setup_and_Run-{SPECS[key]['slug']}.bat"]
    return ["bash", root / f"Setup_and_Run-{SPECS[key]['slug']}.command"]


@pytest.mark.e2e
@e2e
@pytest.mark.parametrize("key", sorted(TOOLS))
def test_bootstrap_end_to_end(key, tmp_path):
    root = copy_tool(key, tmp_path)
    boot = root / "scripts" / "bootstrap.py"
    # 1. First run through this system's launcher: provisions .venv and proves it.
    first = run([*launcher(root, key), "--setup-only"], root)
    assert first.returncode == 0, first.stdout[-3000:] + first.stderr[-2000:]
    assert "Environment proven" in first.stdout
    assert json.loads((root / "files" / "runtime" / "bootstrap-state.json").read_text())["result"] == "pass"
    assert (root / "files" / "test-logs" / "setup-and-run-latest.log").is_file()
    assert run([venv_py(root), boot, "--venv-check"], root).returncode == 0
    # requirements.txt names every package that was installed, and projects.toml the longest file on Windows,
    # where paths have a limit (elsewhere the folders inside .venv have longer names).
    frozen = {line.split("==")[0].lower().replace("_", "-") for line in run([venv_py(root), "-m", "pip", "freeze"], root).stdout.split()}
    assert frozen == {name.lower().replace("_", "-") for name in load(boot).requirement_pins()}
    longest = max(len(str(p.relative_to(root))) for p in (root / ".venv").rglob("*"))
    assert os.name != "nt" or longest <= SPECS[key]["longest_path"], f"projects.toml: longest_path is {longest}"
    # 2. Healthy repeat: nothing is reinstalled.
    again = run([HOST, boot, "--setup-only"], root)
    assert again.returncode == 0 and "Environment is healthy" in again.stdout and "Reconciling" not in again.stdout
    # 3. A damaged package is detected even though the success stamp exists, then repaired.
    first_import = SPECS[key]["imports"][1]
    package_dir = site_packages(root) / first_import
    init = package_dir / "__init__.py"
    init.unlink()
    assert run([venv_py(root), boot, "--venv-check"], root).returncode == 3
    fixed = run([HOST, boot, "--setup-only"], root)
    assert fixed.returncode == 0, fixed.stdout[-3000:]
    assert init.is_file() and run([venv_py(root), boot, "--venv-check"], root).returncode == 0
    # The same for packages that only another package needs; contourpy is loaded only when a chart is drawn.
    for package in ("et_xmlfile", "contourpy"):
        if (site_packages(root) / package).is_dir():
            shutil.rmtree(site_packages(root) / package)
            assert run([venv_py(root), boot, "--venv-check"], root).returncode == 3, package
            assert run([HOST, boot, "--setup-only"], root).returncode == 0, package
            assert (site_packages(root) / package / "__init__.py").is_file(), package
    # 4. Version drift (a different openpyxl) is reconciled back to the pin.
    assert run([venv_py(root), "-m", "pip", "install", "-q", "openpyxl==3.1.4"], root).returncode == 0
    assert run([venv_py(root), boot, "--venv-check"], root).returncode == 3
    assert run([HOST, boot, "--setup-only"], root).returncode == 0
    assert "3.1.5" in run([venv_py(root), "-c", "import openpyxl; print(openpyxl.__version__)"], root).stdout
    # 5. A broken .venv interpreter triggers a rebuild from the external Python.
    venv_py(root).unlink()
    rebuilt = run([HOST, boot, "--setup-only"], root)
    assert rebuilt.returncode == 0 and "Creating the project environment" in rebuilt.stdout, rebuilt.stdout[-2000:]
    # 6. Changed requirements.txt invalidates the stamp, forcing a reconcile.
    req = root / "scripts" / "requirements.txt"
    req.write_text(req.read_text() + "\n# comment change\n")
    assert run([venv_py(root), boot, "--venv-check"], root).returncode == 3
    assert run([HOST, boot, "--setup-only"], root).returncode == 0
    # 7. Nothing escaped the tool folder: scratch and cache stayed under files/.
    assert (root / "files" / "temp").is_dir()


@pytest.mark.e2e
@e2e
@pytest.mark.skipif(shutil.which("xvfb-run") is None, reason="needs xvfb-run for a headless GUI start")
@pytest.mark.parametrize("key", sorted(TOOLS))
def test_gui_starts_after_bootstrap(key, tmp_path):
    root = copy_tool(key, tmp_path)
    assert run([HOST, root / "scripts" / "bootstrap.py", "--setup-only"], root).returncode == 0
    # --launch-only proves health, then starts the GUI; a still-running GUI after 8 s is a successful start.
    result = subprocess.run(["timeout", "8", "xvfb-run", "-a", str(venv_py(root)), str(root / "scripts" / "bootstrap.py"), "--launch-only"],
                            cwd=root, capture_output=True, text=True)
    assert result.returncode == 124, result.stdout[-2000:] + result.stderr[-2000:]
    assert "Traceback" not in result.stderr


def test_rendered_text_compares_equal_from_a_crlf_checkout():
    """core.autocrlf gives Python and TOML files CRLF on Windows; launchers stay byte-exact."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("render", ROOT / "_tools" / "bootstrap" / "render.py")
    render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render)
    assert render.same_content(Path("x/bootstrap.py"), b"a\r\nb\r\n", b"a\nb\n") is True
    assert render.same_content(Path("x/config.toml"), b"a\r\nb\r\n", b"a\nb\n") is True
    assert render.same_content(Path("x/bootstrap.py"), b"a\nc\n", b"a\nb\n") is False
    assert render.same_content(Path("x/run.command"), b"a\r\nb\r\n", b"a\nb\n") is False, "a launcher with CRLF would not run on macOS"
    assert render.same_content(Path("x/run.bat"), b"a\nb\n", b"a\r\nb\r\n") is False, "cmd.exe needs CRLF"


def test_zip_builder_gives_the_same_bytes_on_every_platform():
    import importlib.util
    import sys as _sys

    spec = importlib.util.spec_from_file_location("build_project_zips", ROOT / "_tools" / "build_project_zips.py")
    zips = importlib.util.module_from_spec(spec)
    _sys.modules["build_project_zips"] = zips
    spec.loader.exec_module(zips)
    assert zips.content_for("scripts/main.py", b"x\r\ny\r\n") == b"x\ny\n", "a CRLF checkout packages canonical LF text"
    assert zips.content_for("README.md", b"x\r\n") == b"x\n"
    assert zips.content_for("run.bat", b"x\ny\n") == b"x\r\ny\r\n"
    assert zips.content_for("run.command", b"x\r\ny\n") == b"x\ny\n"
    binary = bytes(range(256)) + b"\r\n"
    assert zips.content_for("files/CPI.xlsx", binary) == binary, "binary files are never rewritten"
    # Order: by path components, case-sensitively, whatever the platform's path comparison does.
    names = sorted(["scripts/b.py", "README.md", "config.toml", "scripts/A.py", "scripts-x/c.py"], key=zips.sort_key)
    assert names == ["README.md", "config.toml", "scripts/A.py", "scripts/b.py", "scripts-x/c.py"]
