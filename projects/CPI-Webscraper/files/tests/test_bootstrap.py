import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from unittest.mock import Mock
import pytest
import bootstrap as b
from cpi_config import ROOT, VERSION, ConfigError

windows = pytest.mark.skipif(os.name != 'nt', reason='setup and the launcher are for Windows')

@pytest.fixture
def root(tmp_path,monkeypatch):
    (tmp_path/'scripts').mkdir()
    for name in ('config-default.toml','requirements.txt'):
        (tmp_path/'scripts'/name).write_bytes((ROOT/'scripts'/name).read_bytes())
    monkeypatch.setattr(b,'path_problem',lambda folder:'')  # where the tests happen to run is not the point
    return tmp_path

def test_supported():
    assert b.supported((3,11,0,'final',0))
    assert b.supported((3,14,0,'final',0))
    assert not b.supported((3,15,0,'final',0))
    assert not b.supported((3,14,0,'candidate',1))

def test_healthy_repeat(root,monkeypatch):
    monkeypatch.setattr(b,'probe',lambda *args:True)
    run=Mock()
    monkeypatch.setattr(b,'run_command',run)
    b.reconcile(root); b.reconcile(root)
    run.assert_not_called()
    assert (root/'config.toml').exists()

@pytest.mark.parametrize('existing',[False,True])
def test_missing_broken_venv(root,monkeypatch,existing):
    if existing:
        (root/'.venv').mkdir()
        (root/'.venv/broken').touch()
    monkeypatch.setattr(b,'probe',Mock(side_effect=[False,True,True]))
    def run(args,root):
        (root/'.venv/Scripts').mkdir(parents=True)
    monkeypatch.setattr(b,'run_command',run)
    b.reconcile(root)
    assert (root/'.venv/Scripts').exists()
    assert not list((root/'files/temp/bootstrap').glob('venv-backup-*'))

def test_rebuild_rollback(root,monkeypatch):
    (root/'.venv').mkdir()
    (root/'.venv/keep').touch()
    monkeypatch.setattr(b,'probe',lambda *args:False)
    monkeypatch.setattr(b,'run_command',Mock(side_effect=b.BootstrapError('failed')))
    with pytest.raises(b.BootstrapError): b.reconcile(root)
    assert (root/'.venv/keep').exists()

@pytest.mark.parametrize('damaged',[False,True])
def test_stale_or_missing_import(root,monkeypatch,damaged):
    monkeypatch.setattr(b,'probe',Mock(side_effect=[True,False,False,True] if damaged else [True,False,True,True]))
    run=Mock()
    monkeypatch.setattr(b,'run_command',run)
    b.reconcile(root)
    assert run.call_count == (3 if damaged else 2)
    assert any('--force-reinstall' in call.args[0] for call in run.call_args_list) == damaged

def test_malformed_config_stops_repair(root,monkeypatch):
    (root/'config.toml').write_text('broken = [')
    run=Mock()
    monkeypatch.setattr(b,'run_command',run)
    with pytest.raises(ConfigError): b.reconcile(root)
    run.assert_not_called()
    assert (root/'config.toml').read_text()=='broken = ['

def test_repair_containment(root):
    with pytest.raises(b.BootstrapError): b.contained(root,root)
    with pytest.raises(b.BootstrapError): b.contained(root.parent/'outside',root)

def fake_pip(monkeypatch, fails=()):
    """Records the installer steps; 'venv' creates the folder; a step named in fails raises as a failed pip does."""
    calls = []
    def run(args, root):
        calls.append([str(a) for a in args])
        if 'venv' in calls[-1]: (root/'.venv/Scripts').mkdir(parents=True)
        for step in fails:
            if step in calls[-1]: raise b.BootstrapError(step + ' failed')
    monkeypatch.setattr(b,'run_command',run)
    return calls

@windows
@pytest.mark.parametrize('reinstall_fails',[False,True])
def test_damage_that_reinstalling_does_not_repair_gets_a_new_environment(root,monkeypatch,reinstall_fails):
    # pip refuses to replace a package whose file list is gone, or replaces it without curing the damage.
    (root/'.venv').mkdir(); (root/'.venv/old').touch()
    calls = fake_pip(monkeypatch, ['--force-reinstall'] if reinstall_fails else [])
    monkeypatch.setattr(b,'probe',Mock(side_effect=[True,False,False]+([] if reinstall_fails else [False])+[True,True]))
    b.reconcile(root)
    assert sum('venv' in c for c in calls)==1
    assert not (root/'.venv/old').exists()
    assert not list((root/'files/temp/bootstrap').glob('venv-backup-*'))

@windows
def test_old_environment_returns_when_the_new_one_cannot_be_filled(root,monkeypatch):
    (root/'.venv').mkdir(); (root/'.venv/old').touch()
    fake_pip(monkeypatch, ['-r'])  # no internet connection
    monkeypatch.setattr(b,'probe',Mock(side_effect=[False,True,False]))
    with pytest.raises(b.BootstrapError): b.reconcile(root)
    assert (root/'.venv/old').exists()
    assert not list((root/'files/temp/bootstrap').glob('venv-backup-*'))

def test_incomplete_copy_is_named_before_anything_is_set_up(tmp_path,monkeypatch,capsys):
    assert set(b.PROGRAM_FILES)=={p.name for p in (ROOT/'scripts').iterdir() if p.is_file()}-{'bootstrap.py','verify.py'}
    shutil.copytree(ROOT/'scripts',tmp_path/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
    monkeypatch.setattr(b,'ROOT',tmp_path)
    monkeypatch.setattr(b,'reconcile',lambda: pytest.fail('nothing may be set up'))
    monkeypatch.setattr(sys,'argv',['bootstrap.py'])
    for name in b.PROGRAM_FILES:
        kept=(tmp_path/'scripts'/name).read_bytes(); (tmp_path/'scripts'/name).unlink()
        assert b.main()==1
        out=capsys.readouterr().out
        assert name in out and 'Extract the whole ZIP' in out
        (tmp_path/'scripts'/name).write_bytes(kept)

def test_network_folder_uses_this_pcs_temp_folder():
    local=b.scratch_environment(r'C:\Tools\CPI-Webscraper')
    assert local['TEMP']==local['TMP']==r'C:\Tools\CPI-Webscraper\files\temp\bootstrap'
    share=b.scratch_environment('\\\\server\\share\\CPI-Webscraper')  # pip cannot install from a temp folder there
    assert 'TEMP' not in share and 'TMP' not in share and share['PIP_CACHE_DIR'].startswith('\\\\server')

def test_a_folder_path_that_is_too_long_is_named():
    room=259-1-b.LONGEST_INSTALLED_PATH
    assert b.path_problem('C'*room)==''
    assert f'{room+1} characters' in b.path_problem('C'*(room+1)) and f'at most {room}' in b.path_problem('C'*(room+1))

@windows
def test_a_long_path_is_the_reason_given_when_setup_fails_there(root,monkeypatch):
    fake_pip(monkeypatch, ['-r'])
    monkeypatch.setattr(b,'probe',Mock(side_effect=[False,True,False]))
    monkeypatch.setattr(b,'path_problem',lambda r:'The path of this folder is too long: 230 characters.')
    with pytest.raises(b.BootstrapError,match='230 characters.*-r failed'): b.reconcile(root)

def test_the_installers_own_error_is_shown(root,capsys):
    with pytest.raises(b.BootstrapError):
        b.run_command([sys.executable,'-c','print("noise"); print("ERROR: No space left on device"); raise SystemExit(1)'],root)
    assert 'No space left on device' in capsys.readouterr().out
    b.run_command([sys.executable,'-c','print("quiet when it works")'],root)
    assert capsys.readouterr().out==''

def test_installer_output_may_name_a_folder_outside_this_pcs_code_page(root,monkeypatch,capsys):
    for name in ('PYTHONUTF8','PYTHONIOENCODING'): monkeypatch.delenv(name,raising=False)
    b.run_command([sys.executable,'-c',r'print("Outils \u6771\u4eac")'],root)  # as pip does with its own path
    with pytest.raises(b.BootstrapError):
        b.run_command([sys.executable,'-c',r'print("Outils \u6771\u4eac"); raise SystemExit(1)'],root)
    assert 'Outils \u6771\u4eac' in capsys.readouterr().out

@windows
def test_a_folder_name_python_cannot_use_is_named(root,monkeypatch):
    folder=root/'a;b'; (folder/'scripts').mkdir(parents=True)
    monkeypatch.setattr(b,'run_command',lambda args,root: pytest.fail('nothing is started'))
    with pytest.raises(b.BootstrapError,match='contains ";"'): b.new_environment(folder)

def test_exit_code_of_a_crash_is_passed_on():
    assert [b.exit_code(c) for c in (0,2,7,0xC0000005)]==[0,2,7,-1073741819]

def test_download_needs_no_test_tools():
    assert 'pytest' not in b.requirements(ROOT) and not any('pytest' in m for m in b.IMPORTS)
    assert 'pytest==' in (ROOT/'files/tests/requirements.txt').read_text(encoding='utf-8')

def test_one_version_everywhere():
    for path in [ROOT/'README.md',ROOT/'Setup_and_Run-cpi-webscraper.bat',*(ROOT/'scripts').glob('*.py')]:
        for found in re.findall(r"(?:CPI-Webscraper[ /]|^VERSION = ['\"])(\d+\.\d+\.\d+)",path.read_text(encoding='utf-8'),re.M):
            assert found==VERSION,(path.name,found)

@pytest.fixture
def launcher(tmp_path):
    """The real launcher beside a stand-in bootstrap that prints its arguments and ends with the code asked for."""
    folder=tmp_path/'My Tools (new) & more'/'CPI-Webscraper'
    (folder/'scripts').mkdir(parents=True)
    shutil.copy2(ROOT/'Setup_and_Run-cpi-webscraper.bat',folder)
    (folder/'scripts/bootstrap.py').write_text('import os,sys\nprint("bootstrap ran",sys.argv[1:])\nsys.exit(int(os.environ.get("CODE","0")))\n')
    def run(*args,folder=folder,**env):
        line=f'cmd.exe /d /s /c ""{folder}\\Setup_and_Run-cpi-webscraper.bat" {" ".join(args)}"'
        return subprocess.run(line,cwd=os.environ['SystemRoot'],env={**os.environ,**env},stdin=subprocess.DEVNULL,capture_output=True,text=True,errors='replace',timeout=120)
    return folder,run

@windows
def test_launcher_is_quiet_without_the_py_command_and_passes_the_exit_code_on(launcher):
    _,run=launcher
    # A PC whose Python was installed by this launcher has no py.exe; its folder is left out of PATH here.
    path=os.pathsep.join(p for p in os.environ['PATH'].split(os.pathsep) if p and not (Path(p)/'py.exe').exists())
    result=run('--check-only',PATH=path)
    assert result.returncode==0 and "bootstrap ran ['--check-only']" in result.stdout,(result.stdout,result.stderr)
    assert result.stderr==''
    assert run('--check-only',PATH=path,CODE='7').returncode==7

@windows
def test_launcher_alone_asks_for_the_whole_zip(launcher,tmp_path):
    folder,run=launcher
    alone=tmp_path/'alone'; alone.mkdir()
    shutil.copy2(folder/'Setup_and_Run-cpi-webscraper.bat',alone)
    result=run('--check-only',folder=alone)
    assert result.returncode==1 and 'Extract the whole ZIP' in result.stdout and "can't open file" not in result.stderr
    assert [p.name for p in alone.iterdir()]==['Setup_and_Run-cpi-webscraper.bat']

@windows
def test_launcher_in_a_folder_that_is_too_deep_says_so(launcher,tmp_path):
    # From a folder whose path has more than 258 characters cmd.exe starts no program: Python looked missing there.
    folder,run=launcher
    for length in (258,259):
        deep=str(tmp_path/str(length))
        while length-len(deep)>1: deep+='\\'+'d'*min(length-len(deep)-1,100)
        deep=deep.ljust(length,'d')
        try:
            shutil.copytree(folder,'\\\\?\\'+deep)
            result=run('--check-only',folder=deep)
        finally: shutil.rmtree('\\\\?\\'+str(tmp_path/str(length)),ignore_errors=True)
        said='path of this folder is too long' in result.stdout
        assert said==(length>258) and (not said or result.returncode==1 and 'Python' not in result.stdout),(length,result.stdout,result.stderr)
