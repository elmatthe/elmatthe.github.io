"""ASSESS -> RECONCILE -> REPAIR/PROVISION -> PROVE -> LAUNCH -> REPORT."""
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parent.parent
IMPORTS = ('tkinter', 'requests', 'dateutil.relativedelta', 'dateutil.tz', 'openpyxl', 'pythoncom', 'win32com.client')
# The program's own files in scripts/; one missing means the ZIP was not extracted whole.
PROGRAM_FILES = ('config-default.toml', 'cpi_config.py', 'cpi_webscraper.py', 'data_sources.py', 'requirements.txt', 'workbook_io.py')
# Without long-path support Windows opens files only up to 259 characters; setup creates files up to 107 below this folder.
MAX_PATH = 259
LONGEST_INSTALLED_PATH = 107

class BootstrapError(ValueError):
    pass

def supported(version):
    return (3,11) <= tuple(version[:2]) <= (3,14) and version[3] == 'final'

def requirements(root):
    result = {}
    for line in (root/'scripts/requirements.txt').read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        match = re.fullmatch(r'([A-Za-z0-9_-]+)==([0-9][A-Za-z0-9.]*)', line)
        if not match or match[1] in result:
            raise BootstrapError('requirements.txt must contain unique exact package pins.')
        result[match[1]] = match[2]
    if not result:
        raise BootstrapError('requirements.txt is empty.')
    return result

def probe(python, root, dependencies=False):
    code = 'import sys,json,tkinter,venv; print(json.dumps([list(sys.version_info),sys.prefix,sys.base_prefix]))'
    if dependencies:
        pins = requirements(root)
        # Also the packages only another package needs: their modules and libraries as pip recorded them.
        code = ('import csv,importlib,importlib.metadata as md,os; '
                + f'[importlib.import_module(m) for m in {IMPORTS!r}]; '
                + f'assert all(md.version(k)==v for k,v in {pins!r}.items()); '
                + "rows=[(d,r[0],r[-1]) for d in md.distributions() for r in csv.reader((d.read_text('RECORD') or '').splitlines()) "
                + "if r[-1].isdigit() and (r[0].lower().endswith(('.pyd','.dll')) or (r[0].count('/')<=1 and r[0].endswith('.py')))]; "
                + 'assert all(os.stat(d.locate_file(p)).st_size==int(n) for d,p,n in rows)')
    try:
        p = subprocess.run([str(python), '-I', '-c', code], capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode:
            return False
        if dependencies:
            return True
        version, prefix, base = json.loads(p.stdout)
        return supported(version) and Path(prefix).resolve() == (root/'.venv').resolve() and prefix != base
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False

def contained(path, root):
    resolved, root = path.resolve(), root.resolve()
    is_link = path.is_symlink() or (path.exists() and bool(getattr(path.lstat(), 'st_file_attributes', 0) & 1024))
    if resolved == root or root not in resolved.parents or is_link:
        raise BootstrapError('Refusing to repair an environment outside this project or through a link.')
    return resolved

def scratch_environment(root):
    """Installer scratch files stay in this folder. pip cannot install from a temporary folder on a network
    path (\\\\server\\share, also behind a mapped drive letter), so there this PC's own is used."""
    folder = str(root)
    env = {'PIP_CACHE_DIR': folder + r'\files\temp\pip', 'PYTHONIOENCODING': 'utf-8'}
    if not folder.startswith('\\\\'):
        env.update(TEMP=folder + r'\files\temp\bootstrap', TMP=folder + r'\files\temp\bootstrap')
    return env

def path_problem(root):
    """Why this folder's path is too long for the files setup puts into it; empty when it is not."""
    length, room = len(str(root)), MAX_PATH - 1 - LONGEST_INSTALLED_PATH
    if length <= room:
        return ''
    return (f'The path of this folder is too long: {length} characters. Windows opens every file this program needs only when it is at most {room}. '
            'Move the whole folder to a shorter path, for example C:\\Tools\\CPI-Webscraper, and run the launcher there.')

def run_command(args, root):
    for folder in ('files/temp/bootstrap', 'files/temp/pip'):
        contained(root/folder,root)
        (root/folder).mkdir(parents=True, exist_ok=True)
    result = subprocess.run([str(a) for a in args], cwd=root, env={**os.environ, **scratch_environment(root)},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        # The installer runs without a window of its own; without these lines its reason would be lost.
        print('\n'.join('    ' + line for line in result.stdout.strip().splitlines()[-12:]))
        raise BootstrapError('Environment provisioning failed. Check connectivity, disk space and permissions; run this launcher again to retry repair.')

def put_back(backup, root):
    """The previous environment returns when the new one could not be completed."""
    if backup is None or not backup.exists():
        return
    if (root/'.venv').exists():
        shutil.rmtree(contained(root/'.venv',root))
    backup.rename(root/'.venv')

def new_environment(root):
    """A new, empty .venv. Returns where the previous one was put aside, or None."""
    if os.pathsep in str(root):
        raise BootstrapError(f'The path of this folder contains "{os.pathsep}", and Python cannot create its environment there. '
                             'Rename the folder without it and run the launcher again.')
    venv = root/'.venv'
    backup = None
    if Path(sys.prefix).resolve() == venv.resolve():
        raise BootstrapError('Cannot rebuild the interpreter running bootstrap. Use the batch launcher with a base Python.')
    contained(venv, root)
    if venv.exists():
        backup = root/'files/temp/bootstrap'/('venv-backup-'+uuid.uuid4().hex)
        contained(backup, root)
        backup.parent.mkdir(parents=True, exist_ok=True)
        venv.rename(backup)
    try:
        run_command([sys.executable,'-m','venv',venv],root)
        if not probe(venv/'Scripts/python.exe',root):
            raise BootstrapError('New private Python failed its runtime health check.')
    except Exception:
        if venv.exists():
            shutil.rmtree(contained(venv,root))
        put_back(backup, root)
        raise
    return backup

def install(root):
    """Install the pinned packages; reinstall them all when files are damaged. True when they are proven."""
    pip = [root/'.venv/Scripts/python.exe','-m','pip','install','--disable-pip-version-check']
    run_command([pip[0],'-m','ensurepip','--upgrade'],root)
    run_command([*pip,'-r',root/'scripts/requirements.txt'],root)
    if probe(pip[0],root,True):
        return True
    # Metadata may match while package files are damaged.
    run_command([*pip,'--force-reinstall','-r',root/'scripts/requirements.txt'],root)
    return probe(pip[0],root,True)

def reconcile(root=ROOT):
    root = Path(root).resolve()
    if os.name != 'nt' or not supported(sys.version_info):
        raise BootstrapError('Use stable Python 3.11 through 3.14 on Windows with desktop Excel.')
    # Invalid user settings stop setup before any application or Excel launch.
    from cpi_config import ensure_config
    config = ensure_config(root)
    requirements(root)
    python = root/'.venv/Scripts/python.exe'
    backup, created = None, False
    try:
        if not probe(python, root):
            print('[bootstrap] Repair/provision: private Python environment.')
            backup, created = new_environment(root), True
        if not probe(python,root,True):
            print('[bootstrap] Reconcile: pinned dependencies and imports.')
            try:
                proven = install(root)
            except BootstrapError:
                if created:
                    raise
                proven = False
            if not proven and not created and not path_problem(root):
                # Damage that reinstalling cannot repair, such as a package without its file list.
                print('[bootstrap] Repair: building the private Python environment again.')
                backup = new_environment(root)
                proven = install(root)
            if not proven:
                raise BootstrapError('Required imports or versions remain unhealthy after repair.')
    except Exception as error:
        put_back(backup, root)
        if isinstance(error, BootstrapError) and path_problem(root):
            raise BootstrapError(f'{path_problem(root)} What failed: {error}') from None
        raise
    if backup is not None:
        shutil.rmtree(contained(backup,root))
    print('[bootstrap] Proved: supported environment, exact pins, imports and config.')
    return python, config

def exit_code(returncode):
    """Windows reports a crash as an unsigned number, which Python cannot exit with."""
    return returncode - 2**32 if returncode >= 2**31 else returncode

def main():
    if sys.argv[1:] not in ([], ['--check-only']):
        print('Usage: bootstrap.py [--check-only]')
        return 2
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(errors='replace')  # a folder name outside this PC's code page must not stop a message
    missing = [name for name in PROGRAM_FILES if not (ROOT/'scripts'/name).is_file()]
    if missing:
        print(f'[bootstrap] scripts\\{missing[0]} is missing. Extract the whole ZIP again and keep the folder together.')
        return 1
    try:
        python, _ = reconcile()
        if '--check-only' not in sys.argv:
            from cpi_config import VERSION
            print(f'[bootstrap] Launch: CPI-Webscraper {VERSION}')
            code = exit_code(subprocess.call([str(python),str(ROOT/'scripts/cpi_webscraper.py')],cwd=ROOT))
            if code:
                print(f'[bootstrap] The program ended with an error (exit code {code}). Setup is healthy; what the program itself reported is above.')
            return code
        return 0
    except ValueError as error:
        print('[bootstrap] ' + str(error))
        return 1
    except OSError:
        # User config and subprocess errors must never echo credential-bearing content.
        print('[bootstrap] Setup failed. Check config.toml against scripts/config-default.toml, supported Python, connectivity and file permissions. Existing user config is preserved.')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
