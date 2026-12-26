from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from config import ensure_directory, get_exports_dir, get_plots_dir, get_website_assets_dir  # noqa: E402


def temp_config_dir(name: str) -> Path:
    path = Path(__file__).resolve().parents[2] / "files" / "run-temp" / name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def test_ensure_directory_creates_missing_folder():
    target = temp_config_dir("config-dir") / "new-export-folder"
    created = ensure_directory(target)
    assert created.exists()
    assert created.is_dir()


def test_project_output_directories_exist():
    assert get_exports_dir().is_dir()
    assert get_plots_dir().is_dir()
    assert get_website_assets_dir().is_dir()


def test_every_package_the_program_needs_is_pinned():
    """The launcher checks and repairs the packages requirements.txt names, so it has to name them all."""
    from importlib import metadata

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    text = (Path(__file__).resolve().parents[2] / "scripts" / "requirements.txt").read_text(encoding="utf-8")
    pins = {canonicalize_name(line.split("==")[0]) for line in text.splitlines() if "==" in line and not line.startswith("#")}
    for name in pins:
        for needed in map(Requirement, metadata.requires(name) or ()):
            if needed.marker is None or needed.marker.evaluate({"extra": ""}):
                assert canonicalize_name(needed.name) in pins, f"{name} needs {needed.name}, which requirements.txt does not pin"
