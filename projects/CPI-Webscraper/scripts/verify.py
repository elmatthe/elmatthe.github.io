"""Fast offline release gate for CPI-Webscraper."""
import importlib.metadata
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from bootstrap import requirements, IMPORTS
from cpi_config import ROOT, SUPPORTED_IDS, load_config


# What FRED gives out: 32 small letters and digits. A new clone holds no key to compare with, so the form has to do.
FRED_KEY=re.compile(rb'(?<![0-9A-Za-z])[0-9a-z]{32}(?![0-9A-Za-z])')


def git(*args):
    return subprocess.run(['git',*args],cwd=ROOT,capture_output=True,text=True)


def versions(name):
    """A file as it is and as the next commit would have it, None where there is none. After 'git add' the two can differ."""
    path=ROOT/name
    staged=subprocess.run(['git','show',':./'+name],cwd=ROOT,capture_output=True)
    return (path.read_bytes() if path.is_file() else None), (staged.stdout if staged.returncode==0 else None)


def with_a_key(names,keys,tracked=()):
    """The files that hold one of these keys or anything of a key's form, as they are or as the next commit would have them.
    A tracked file of which Git cannot show the staged version counts too: nobody knows what is in it."""
    found=[]
    for name in names:
        here,staged=versions(name)
        if (staged is None and name in tracked) or any(data and (FRED_KEY.search(data) or any(key in data for key in keys)) for data in (here,staged)): found.append(name)
    return found


def example_is_blank_default():
    """config.example.toml has the default's settings and a blank key, in the folder and in the next commit."""
    for example,default in zip(versions('config.example.toml'),versions('scripts/config-default.toml')):
        example,default=(tomllib.loads(data.decode('utf-8')) for data in (example,default))
        if example!=default or example['fred']['api_key']: return False
    return True


def main():
    checks=[]
    def record(label,ok):
        checks.append(bool(ok)); print('[verify] '+('PASS ' if ok else 'FAIL ')+label,flush=True)
    try:
        pins=requirements(ROOT)
        record('dependency pins/installed versions',all(importlib.metadata.version(k)==v for k,v in pins.items()))
        for module in IMPORTS: __import__(module)
        record('required imports',True)
    except Exception:
        record('dependency pins/imports',False)
    try:
        config=load_config(ROOT/'scripts/config-default.toml')
        record('default TOML, final A-S IDs, blank key and backfill disabled',tuple(c.id for c in config.columns)==SUPPORTED_IDS and not config.api_key and config.add_missing_data is False)
    except Exception:
        record('default TOML',False)
    try:
        record('config.example.toml, the same settings and a blank key',load_config(ROOT/'config.example.toml')==load_config(ROOT/'scripts/config-default.toml') and example_is_blank_default())
    except Exception:
        record('config.example.toml',False)
    candidates=git('ls-files','--cached','--others','--exclude-standard')
    files=candidates.stdout.splitlines()
    tracked=git('ls-files').stdout.splitlines()
    secret_paths=['config.toml','files/config.json','files/fred_api_key.md']
    exposed=[p+' is tracked' if p in tracked else p+' is not ignored' for p in secret_paths if p in tracked or git('check-ignore','--quiet',p).returncode]
    record('secret files ignored/untracked'+(': '+', '.join(exposed) if exposed else ''),not exposed)
    keys=[]
    try:
        obj=tomllib.loads((ROOT/'config.toml').read_text(encoding='utf-8-sig'))
        key=obj.get('fred',{}).get('api_key')
        if isinstance(key,str) and key.strip(): keys.append(key.strip().encode())
    except (OSError,ValueError,AttributeError): pass
    try:
        obj=json.loads((ROOT/'files/config.json').read_text(encoding='utf-8-sig'))
        key=obj.get('fred_api_key')
        if isinstance(key,str) and key.strip(): keys.append(key.strip().encode())
    except (OSError,ValueError,AttributeError): pass
    held=with_a_key(files,keys,tracked)
    record('credential values absent from publishable files'+(': '+', '.join(held) if held else ''),not held)
    allowed={'scripts','files','md-instructions','README.md','.gitignore','config.example.toml','Setup_and_Run-cpi-webscraper.bat'}
    # A tracked secret file is reported above, once.
    unexpected=sorted({Path(f).parts[0] for f in files if f not in secret_paths}-allowed)
    record('shipped root structure'+(': '+', '.join(unexpected) if unexpected else ''),candidates.returncode==0 and not unexpected)
    stale=re.compile(r'CPI Dashboard Downloader|cpi_dashboard_downloader|Setup_and_Run-cpi_automation|delete_rows\(')
    surfaces=[ROOT/'README.md',ROOT/'Setup_and_Run-cpi-webscraper.bat',* (ROOT/'scripts').glob('*.py'),*(ROOT/'md-instructions').glob('*.md')]
    # The temporary implementation drop is removed only at the final checkpoint.
    surfaces=[p for p in surfaces if not p.name.startswith('md-instructions') and p.name!='verify.py']
    record('branding/obsolete entry points',not any(stale.search(p.read_text(encoding='utf-8')) for p in surfaces))
    required=['bootstrap.py','cpi_webscraper.py','cpi_config.py','data_sources.py','workbook_io.py','config-default.toml']
    record('application structure',all((ROOT/'scripts'/n).is_file() for n in required))
    shipped=(ROOT/'README.md').read_text(encoding='utf-8')
    record('README names no file that the download leaves out',not any(n in shipped for n in ('verify.py','files/tests','files\\tests','md-instructions')))
    record('permanent documentation',all((ROOT/'md-instructions'/n).is_file() for n in ('Briefing.md','Changelog.md','Decisions.md','Handoff.md')))
    result=subprocess.run([sys.executable,'-m','pytest',str(ROOT/'files/tests'),'-q','-p','no:cacheprovider','-p','no:faulthandler'],cwd=ROOT)
    record('pytest',result.returncode==0)
    print('[verify] '+('PASS' if all(checks) else 'FAIL'))
    return int(not all(checks))

if __name__=='__main__':
    raise SystemExit(main())
