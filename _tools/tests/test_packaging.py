"""What a user downloads: sizes shown on the site, versions, requirements and the files a README names."""
from __future__ import annotations

import importlib.util
import re
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = ROOT / "projects"


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


zips = _module(ROOT / "_tools" / "build_project_zips.py", "build_project_zips_for_packaging")
TOOLS = sorted(zips.SPECS)


def site_data() -> dict[str, dict[str, str]]:
    """_data/tool_projects.yml: two levels of plain `key: value` lines, read without a YAML library."""
    data: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in (ROOT / "_data" / "tool_projects.yml").read_text(encoding="utf-8").splitlines():
        top = re.fullmatch(r"([a-z-]+):", line)
        pair = re.fullmatch(r"  ([a-z_]+): *(.*)", line)
        if top:
            current = data.setdefault(top[1], {})
        elif pair:
            current[pair[1]] = pair[2].strip('"')
    return data


def members(key: str) -> set[str]:
    with zipfile.ZipFile(PROJECTS / zips.SPECS[key].zip_name) as archive:
        return {name.split("/", 1)[1] for name in archive.namelist()}


def read(key: str, name: str) -> str:
    with zipfile.ZipFile(PROJECTS / zips.SPECS[key].zip_name) as archive:
        return archive.read(f"{zips.SPECS[key].folder}/{name}").decode("utf-8")


@pytest.mark.parametrize("key", TOOLS)
def test_the_size_shown_on_the_site_is_the_size_of_the_download(key):
    shown = site_data()[key]
    assert shown["zip_name"] == zips.SPECS[key].zip_name
    assert shown["zip_size"] == zips.human_size((PROJECTS / shown["zip_name"]).stat().st_size)


def test_the_builder_writes_and_checks_the_sizes(tmp_path, monkeypatch, capsys):
    page = tmp_path / "tool_projects.yml"
    page.write_text("a:\n  zip_name: a.zip\n  zip_size: 1 KB\nb:\n  zip_name: b.zip\n  zip_size: 2 KB\n", encoding="utf-8", newline="")
    monkeypatch.setattr(zips, "SITE_DATA", page)
    assert zips.shown_size("b.zip") == "2 KB"
    zips.write_size("b.zip", "3 KB")
    assert page.read_text(encoding="utf-8") == "a:\n  zip_name: a.zip\n  zip_size: 1 KB\nb:\n  zip_name: b.zip\n  zip_size: 3 KB\n", "only that line"
    monkeypatch.setattr(zips, "SPECS", {"monte-carlo": zips.SPECS["monte-carlo"]})
    page.write_text(f"mc:\n  zip_name: {zips.SPECS['monte-carlo'].zip_name}\n  zip_size: 1 KB\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["build_project_zips.py", "--check"])
    assert zips.main() == 1 and "1 KB" in capsys.readouterr().out, "a stale size fails the check that CI runs"


@pytest.mark.parametrize("key", TOOLS)
def test_texts_have_ordinary_line_ends(key):
    """LF, or CRLF in the Windows launcher. One stray carriage return is enough for Git to store a
    whole file with Windows line ends, and for editors to show an empty line that is not one."""
    with zipfile.ZipFile(PROJECTS / zips.SPECS[key].zip_name) as archive:
        texts = [name for name in archive.namelist() if Path(name).suffix.lower() in {*zips.TEXT_SUFFIXES, ".bat", ".command"}]
        assert len(texts) > 5
        odd = [name for name in texts if b"\r" in (archive.read(name).replace(b"\r\n", b"") if name.endswith(".bat") else archive.read(name))]
    assert not odd


@pytest.mark.parametrize("key", TOOLS)
def test_a_download_installs_no_test_tools(key):
    names = {line.split("==")[0].strip().lower() for line in read(key, "scripts/requirements.txt").splitlines() if "==" in line}
    assert names and not names & {"pytest", "pluggy", "iniconfig", "hypothesis", "coverage"}
    assert "pytest" not in read(key, "scripts/bootstrap.py"), "the health check must not need it either"


def test_the_programs_pin_one_version_of_a_package():
    """A package that is raised in one program and forgotten in another stays in a download with the
    faults that were the reason to raise it (Pillow 12.2.0 in Stock, 13.0.0 in Monte Carlo). CPI is
    left out: its requirements belong to its own repository."""
    pins: dict[str, dict[str, str]] = {}
    for key in (key for key in TOOLS if key != "cpi"):
        for line in read(key, "scripts/requirements.txt").splitlines():
            if "==" in line:
                name, version = line.split("#")[0].split("==")
                pins.setdefault(re.sub(r"[-_.]+", "-", name.strip()).lower(), {})[key] = version.strip()
    assert pins["openpyxl"].keys() == {"monte-carlo", "rebalancer", "stock"}, "the lists were read"
    assert {name: by for name, by in pins.items() if len(set(by.values())) > 1} == {}


CREATED_LATER = re.compile(r"^(\.venv|files/(runtime|temp|test-logs|exports|plots|website-assets)|config\.toml|files/config\.json)(/|$)")


@pytest.mark.parametrize("key", TOOLS)
def test_every_file_a_readme_names_is_in_the_download(key):
    """Except what the program creates, and what a sentence says is in the source repository only."""
    inside = members(key)
    folders = {name.rsplit("/", depth)[0] for name in inside for depth in range(1, name.count("/") + 1)}
    text = read(key, "README.md")
    text = "\n\n".join(part for part in text.split("\n\n") if not re.search(r"\b(?:source|website)\s+repository\b", part))
    named = set(re.findall(r"`((?:scripts|files|test-files|md-instructions|_tools)[/\\][^`\s*<>]*)`", text))
    named |= {n for n in re.findall(r"`([A-Za-z0-9_.-]+\.(?:bat|command|toml|md|csv))`", text)}
    unknown = sorted(n for n in (name.replace("\\", "/").rstrip("/") for name in named) if n not in inside and n not in folders and not CREATED_LATER.match(n) and not any(m.endswith("/" + n) for m in inside))
    assert unknown == []
    commands = re.findall(r"(?:scripts|files)[\\/][\w\\/.-]+\.(?:py|bat)", "\n".join(re.findall(r"```\w*\n(.*?)```", text, re.S)))
    assert sorted(c for c in (c.replace("\\", "/") for c in commands) if c not in inside) == []


@pytest.mark.parametrize("key", TOOLS)
def test_one_version_everywhere(key):
    """The site, the launcher settings, the program and the README name the same version. (The Monte Carlo engine and
    the shared market-data package have versions of their own.)"""
    version = site_data()[key]["version"]
    toml = {"monte-carlo": "config.toml", "rebalancer": "config.toml", "stock": "config.toml"}.get(key)
    if toml:
        assert tomllib.loads(read(key, toml))["project"]["version"] == version
    for name in sorted(members(key)):
        if not name.endswith((".py", ".bat", ".command", ".md")):
            continue
        for found in re.findall(r"(?:^(?:APP_)?VERSION\s*=\s*['\"]v?|CPI-Webscraper[ /]|Tool v|Simulator v|Rebalancer v)(\d+\.\d+\.\d+)", read(key, name), re.M):
            assert found == version, f"{name} says {found}"
