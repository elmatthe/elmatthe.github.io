"""The shared launcher and bootstrap, run for real on a small synthetic tool.

The tool's three packages are wheels written here, so the real pip builds, damages and
repairs a real .venv without a network, on Windows and on Linux. alpha imports beta at once and
gamma only from a module the health check does not import, as matplotlib does with contourpy.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == "nt"
PINS = {"alpha": "1.0", "beta": "2.0", "gamma": "3.0"}
MAIN = """import os, sys
import alpha.deep
print("the program ran", os.environ.get("APP_SAYS", ""))
if os.environ.get("APP_RAISES"):
    raise RuntimeError("simulated crash")
sys.exit(int(os.environ.get("APP_EXIT", "0")))
"""


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


render = _module(ROOT / "_tools" / "bootstrap" / "render.py", "render_for_repair_tests")


def wheel(folder: Path, name: str, version: str, files: dict[str, str], requires: tuple[str, ...] = ()) -> None:
    info = f"{name}-{version}.dist-info"
    content = {k: v.encode() for k, v in files.items()}
    content[f"{info}/METADATA"] = (f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n" + "".join(f"Requires-Dist: {r}\n" for r in requires)).encode()
    content[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    record = [f"{path},sha256={base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()},{len(data)}" for path, data in content.items()]
    content[f"{info}/RECORD"] = "\n".join([*record, f"{info}/RECORD,,", ""]).encode()
    with zipfile.ZipFile(folder / f"{name}-{version}-py3-none-any.whl", "w") as archive:
        for path, data in content.items():
            archive.writestr(path, data)


def make_tool(parent: Path, folder: str = "synthetic-tool") -> Path:
    root = parent / folder
    (root / "scripts" / "program").mkdir(parents=True)
    (root / "scripts" / "main.py").write_text(MAIN, encoding="utf-8")
    (root / "scripts" / "program" / "part.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "scripts" / "requirements.txt").write_text("".join(f"{k}=={v}\n" for k, v in PINS.items()), encoding="utf-8")
    spec = {"dir": str(root), "name": "Synthetic Tool", "slug": "synthetic-tool", "version": "1.0", "entry_point": "scripts/main.py", "imports": ["alpha"], "longest_path": 100}
    for path, (data, executable) in render.rendered_files("synthetic", spec).items():
        path.write_bytes(data)
        if executable and not WINDOWS:
            path.chmod(0o755)
    return root


@pytest.fixture(scope="module")
def wheels(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("wheels")
    wheel(folder, "alpha", "1.0", {"alpha/__init__.py": "import beta\n", "alpha/deep.py": "import gamma\n"}, ("beta", "gamma"))
    wheel(folder, "beta", "2.0", {"beta/__init__.py": "", "beta/data.txt": "x"})
    wheel(folder, "gamma", "3.0", {"gamma/__init__.py": "VALUE = 3\n"})
    return folder


def launch(root: Path, wheels: Path, *args: str, cwd: Path | None = None, **env: str) -> subprocess.CompletedProcess:
    """The launcher a user double-clicks: cmd.exe on Windows (quoted as Explorer does), bash elsewhere."""
    # Without PYTHONUTF8 and the like, as on a user's PC: redirected output then has the system's own code page.
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("PIP_", "PYTHON"))}
    environment.update(AI_BOOTSTRAP_TEST_MODE="1", AI_BOOTSTRAP_ASSUME_NO="1", PIP_NO_INDEX="1", PIP_FIND_LINKS=str(wheels), **env)
    if WINDOWS:
        command: object = f'cmd.exe /d /s /c ""{root}\\Setup_and_Run-synthetic-tool.bat" {" ".join(args)}"'
    else:
        command = ["bash", str(root / "Setup_and_Run-synthetic-tool.command"), *args]
    return subprocess.run(command, cwd=cwd or root, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=300)


def site(root: Path) -> Path:
    return root / ".venv" / "Lib" / "site-packages" if WINDOWS else next((root / ".venv").glob("lib/python3.*/site-packages"))


def shown(result: subprocess.CompletedProcess) -> str:
    return (result.stdout + result.stderr)[-3000:]


def log_of(root: Path) -> str:
    return (root / "files" / "test-logs" / "setup-and-run-latest.log").read_text(encoding="utf-8")


def test_setup_repeat_and_every_kind_of_package_damage(wheels, tmp_path):
    root = make_tool(tmp_path)
    first = launch(root, wheels)
    assert first.returncode == 0 and "the program ran" in first.stdout, shown(first)
    again = launch(root, wheels)
    assert again.returncode == 0 and "the program ran" in again.stdout, shown(again)
    assert "Reconciling" not in again.stdout and "Successfully installed" not in again.stdout, "a healthy start installs nothing"

    def damaged(what: str, break_it) -> subprocess.CompletedProcess:
        break_it()
        result = launch(root, wheels)
        assert result.returncode == 0 and "the program ran" in result.stdout, f"{what}: {shown(result)}"
        for name in PINS:
            assert (site(root) / name / "__init__.py").is_file(), f"{what}: {name} was not restored"
        return result

    # DSK-01: a package that is only there because another one needs it.
    damaged("a transitive package is gone", lambda: shutil.rmtree(site(root) / "beta"))
    # The same, where importing the pinned packages does not show it: the program would fail instead.
    damaged("a package imported only by the program is gone", lambda: shutil.rmtree(site(root) / "gamma"))
    damaged("a module was cut off", lambda: (site(root) / "gamma" / "__init__.py").write_text("", encoding="utf-8"))

    # Reinstalling cannot repair this one: pip refuses to replace a package without its file list.
    def without_record():
        shutil.rmtree(site(root) / "beta")
        (site(root) / "beta-2.0.dist-info" / "RECORD").unlink()

    rebuilt = damaged("a package and its file list are gone", without_record)
    assert "Creating the project environment" in rebuilt.stdout, "the environment is built again when reinstalling is not enough"
    assert not list((root / "files" / "temp" / "bootstrap").glob("venv-backup-*")), "the old environment is not left behind"


def test_the_programs_own_exit_code_and_an_honest_log(wheels, tmp_path):
    root = make_tool(tmp_path)
    assert launch(root, wheels, "--setup-only").returncode == 0
    for code in ("2", "7"):
        result = launch(root, wheels, APP_EXIT=code)
        assert result.returncode == int(code), f"exit code {code} is passed on, not taken for 'cancelled': {shown(result)}"
        assert f"exit code {code}" in result.stdout
        assert f"exit code {code}" in log_of(root), "the log named in the message is the log of this start"
        assert "Setup is healthy" in result.stdout and "names the step that failed" not in result.stdout
    crash = launch(root, wheels, APP_RAISES="1")
    assert crash.returncode == 1 and "simulated crash" in crash.stderr
    assert "simulated crash" not in log_of(root) and "without the program's own messages" in crash.stdout
    good = launch(root, wheels)
    assert good.returncode == 0 and "error" not in log_of(root).lower()
    if WINDOWS:  # an access violation: Windows' own code, not -1
        crashed = launch(root, wheels, APP_EXIT="-1073741819")
        assert crashed.returncode == 0xC0000005 and "-1073741819" in crashed.stdout


def test_incomplete_downloads_say_what_to_do(wheels, tmp_path):
    root = make_tool(tmp_path)
    launcher = next(root.glob("Setup_and_Run-*.bat" if WINDOWS else "Setup_and_Run-*.command"))
    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copy2(launcher, alone)
    result = launch(alone, wheels)
    assert result.returncode == 1 and "Extract the whole ZIP" in result.stdout, shown(result)
    assert [p.name for p in alone.iterdir()] == [launcher.name], "nothing is created"
    for missing in ("scripts/main.py", "scripts/requirements.txt", "scripts/program/part.py"):
        kept = (root / missing).read_bytes()
        (root / missing).unlink()
        result = launch(root, wheels)
        assert result.returncode == 10 and missing in result.stdout and "Extract the whole ZIP" in result.stdout, shown(result)
        assert not (root / ".venv").exists(), "found before anything is downloaded"
        (root / missing).write_bytes(kept)


@pytest.mark.skipif(not WINDOWS, reason="a limit of cmd.exe")
def test_a_folder_that_is_too_deep_for_the_launcher(wheels, tmp_path):
    # From a folder whose path has more than 258 characters cmd.exe starts no program: Python looked missing there.
    root = make_tool(tmp_path)
    for length in (258, 259):
        deep = str(tmp_path / str(length))
        while length - len(deep) > 1:
            deep += "\\" + "d" * min(length - len(deep) - 1, 100)
        deep = deep.ljust(length, "d")
        try:
            shutil.copytree(root, "\\\\?\\" + deep)
            result = launch(deep, wheels, "--venv-check", cwd=tmp_path)
        finally:
            shutil.rmtree("\\\\?\\" + str(tmp_path / str(length)), ignore_errors=True)
        said = "path of this folder is too long" in result.stdout
        assert said == (length > 258), f"{length}: {shown(result)}"
        assert not said or (result.returncode == 1 and "Python" not in result.stdout), shown(result)


@pytest.mark.skipif(not WINDOWS, reason="folder names that cmd.exe treats specially")
@pytest.mark.parametrize("folder", ["My Tools (new) & more", "100% ^ sure!", "a,b=c 'd' [e] {f} #g @h ~i `j $k", "Outils \u00c9tude \u6771\u4eac"])
def test_folder_names(wheels, tmp_path, folder):
    root = make_tool(tmp_path / folder)
    result = launch(root, wheels)
    assert result.returncode == 0 and "the program ran" in result.stdout, shown(result)
    assert launch(root, wheels).returncode == 0


def test_a_folder_name_python_cannot_use_is_named(wheels, tmp_path):
    root = make_tool(tmp_path / f"a{os.pathsep}b")
    result = launch(root, wheels)
    assert result.returncode == 10 and f'contains "{os.pathsep}"' in result.stdout and "Rename the folder" in result.stdout, shown(result)
    assert "disk space" not in result.stdout and not (root / ".venv").exists()


@pytest.mark.skipif(not WINDOWS, reason="UNC paths exist on Windows only")
def test_a_network_path(wheels, tmp_path):
    """\\\\localhost\\C$ is a real network path (SMB), reached by an administrator account only."""
    root = make_tool(tmp_path)
    share = Path("\\\\localhost\\" + str(root).replace(":", "$", 1))
    try:
        reachable = (share / "scripts" / "bootstrap.py").is_file()
    except OSError:
        reachable = False
    if not reachable:
        pytest.skip("the administrative share is not reachable from this account")
    first = launch(share, wheels, cwd=Path(os.environ["SystemRoot"]))
    assert "is missing" not in first.stdout, "the file is there: " + shown(first)
    assert first.returncode == 0 and "the program ran" in first.stdout, shown(first)
    again = launch(share, wheels, cwd=Path(os.environ["SystemRoot"]))
    assert again.returncode == 0 and "Successfully installed" not in again.stdout, shown(again)
    # A drive letter mapped to the same share (what pushd does) leads to the same network path.
    mapped = make_tool(tmp_path, "mapped-tool")
    target = "\\\\localhost\\" + str(mapped).replace(":", "$", 1)
    environment = {**os.environ, "AI_BOOTSTRAP_TEST_MODE": "1", "PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(wheels)}
    result = subprocess.run(f'cmd.exe /d /s /c "pushd "{target}" && (call .\\Setup_and_Run-synthetic-tool.bat & popd)"', cwd=os.environ["SystemRoot"], env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=300)
    assert "the program ran" in result.stdout, shown(result)
