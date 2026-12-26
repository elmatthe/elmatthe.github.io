from pathlib import Path
import json
import shutil
import subprocess
import pytest
from cpi_config import ConfigError, SUPPORTED_IDS, ensure_config, load_config, parse_config, save_api_key

TEMPLATE = (Path(__file__).resolve().parents[2] / 'scripts/config-default.toml').read_text(encoding='utf-8')
EXAMPLE = Path(__file__).resolve().parents[2] / 'config.example.toml'

@pytest.fixture
def root(tmp_path):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'files').mkdir()
    (tmp_path / 'scripts/config-default.toml').write_text(TEMPLATE, encoding='utf-8')
    return tmp_path

def test_defaults_and_create(root):
    config = ensure_config(root)
    assert tuple(c.id for c in config.columns) == SUPPORTED_IDS
    assert config.api_key == ''
    assert config.add_missing_data is False
    assert tuple(c.id for c in config.columns[15:]) == ('us_treasury_10y_avg','us_treasury_2y_avg','us_pce_sa','us_core_pce_sa')
    assert (root / 'config.toml').read_text(encoding='utf-8') == TEMPLATE

def test_custom_schema_and_key_preservation(root):
    lines = TEMPLATE.replace('CPI_Downloader', 'Custom').replace('header = "Date"', 'header = "Month"').splitlines(True)
    indices = [i for i, line in enumerate(lines) if '{ id =' in line]
    lines[indices[0]], lines[indices[1]] = lines[indices[1]], lines[indices[0]]
    before = ''.join(lines)
    path = root / 'config.toml'
    path.write_text(before, encoding='utf-8')
    save_api_key('test-only-placeholder', path)
    config = load_config(path)
    assert config.sheet_name == 'Custom'
    assert config.columns[1].header == 'Month'
    assert config.columns[0].id == 'ca_cpi_headline_nsa'
    assert path.read_text(encoding='utf-8') == before.replace('api_key = ""', 'api_key = "test-only-placeholder"')
    assert 'test-only-placeholder' not in repr(config)

@pytest.mark.parametrize('bad', [
    TEMPLATE.replace('id = "date"', 'id = "unknown"'),
    TEMPLATE.replace('    { id = "date", header = "Date" },\n', ''),
    TEMPLATE.replace('id = "date"', 'id = "ca_cpi_headline_nsa"'),
    TEMPLATE.replace('header = "Date"', 'header = " "'),
    TEMPLATE.replace('header = "Date"', 'header = "=1+1"'),
    TEMPLATE + '\n[fred]\napi_key = ""',
    'invalid = [',
])
def test_invalid_preserved(root, bad):
    path = root / 'config.toml'
    path.write_text(bad, encoding='utf-8')
    with pytest.raises(ConfigError):
        ensure_config(root)
    assert path.read_text(encoding='utf-8') == bad

@pytest.mark.parametrize('start', ['=', '+', '-', '@'])
def test_a_header_that_could_start_a_formula_is_named(start):
    with pytest.raises(ConfigError, match='Invalid config.toml') as error:
        parse_config(TEMPLATE.replace('header = "SP by month US"', f'header = "{start}1+1"'))
    assert repr(start + '1+1') in str(error.value) and "'us_sp500_eom'" in str(error.value) and 'preserved' in str(error.value)

@pytest.mark.parametrize('legacy', [{'fred_api_key':'test-only-placeholder'}, {'fred_api_key':12}, {}, []])
def test_legacy(root, legacy):
    path = root / 'files/config.json'
    path.write_text(json.dumps(legacy), encoding='utf-8')
    config = ensure_config(root)
    assert config.api_key == ('test-only-placeholder' if legacy == {'fred_api_key':'test-only-placeholder'} else '')
    assert json.loads(path.read_text()) == legacy
    save_api_key('replacement-placeholder', root / 'config.toml')
    assert ensure_config(root).api_key == 'replacement-placeholder'

def test_old_config_defaults_to_false():
    old = TEMPLATE.split('[sp500_history]')[0]
    assert parse_config(old).add_missing_data is False

@pytest.mark.parametrize('literal,expected', [('true',True),('false',False)])
def test_backfill_boolean(literal,expected,root):
    text = TEMPLATE.replace('add_missing_data = false','add_missing_data = '+literal)
    path=root/'config.toml'
    path.write_text(text,encoding='utf-8')
    save_api_key('test-only-placeholder',path)
    assert load_config(path).add_missing_data is expected

@pytest.mark.parametrize('literal', ['"true"','1','0','[]','{}'])
def test_backfill_strict_boolean(literal):
    with pytest.raises(ConfigError):
        parse_config(TEMPLATE.replace('add_missing_data = false','add_missing_data = '+literal))

def test_backfill_rejects_unknown_setting():
    with pytest.raises(ConfigError): parse_config(TEMPLATE+'unexpected = true\n')

def test_the_example_has_the_default_settings_and_a_blank_key():
    example = load_config(EXAMPLE)
    assert example == parse_config(TEMPLATE)
    assert example.api_key == ''

def test_a_copy_of_the_example_is_a_working_config(root):
    before = EXAMPLE.read_text(encoding='utf-8')
    path = root / 'config.toml'
    path.write_text(before, encoding='utf-8', newline='\n')
    save_api_key('test-only-placeholder', path)
    assert ensure_config(root).api_key == 'test-only-placeholder'
    assert path.read_text(encoding='utf-8') == before.replace('api_key = ""', 'api_key = "test-only-placeholder"')

@pytest.mark.skipif(shutil.which('git') is None, reason='needs Git')
def test_git_does_not_take_the_example_for_the_old_config(tmp_path):
    # config.toml used to be tracked. If Git paired the two files as a rename, 'git stash', 'git pull', 'git stash pop' in
    # a clone from that time would move a saved API key out of config.toml into the tracked example.
    for folder, name, text in (('old', 'config.toml', TEMPLATE), ('new', EXAMPLE.name, EXAMPLE.read_text(encoding='utf-8'))):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_text(text, encoding='utf-8', newline='\n')
    changes = subprocess.run(['git', 'diff', '--no-index', '--name-status', '-M', 'old', 'new'], cwd=tmp_path, capture_output=True, text=True).stdout
    assert sorted(line.split()[0] for line in changes.splitlines()) == ['A', 'D'], changes

@pytest.mark.skipif(shutil.which('git') is None, reason='needs Git')
def test_verify_sees_a_key_that_is_only_staged(tmp_path, monkeypatch):
    # Typed into the example, added, and then blanked only in the file: the next commit would still hold the key.
    import verify
    monkeypatch.setattr(verify, 'ROOT', tmp_path)
    git = lambda *args: subprocess.run(['git', *args], cwd=tmp_path, check=True, capture_output=True)
    git('init', '-q')
    (tmp_path / 'scripts').mkdir()
    example = tmp_path / EXAMPLE.name
    blank = EXAMPLE.read_text(encoding='utf-8')
    example.write_text(blank, encoding='utf-8')
    (tmp_path / 'scripts/config-default.toml').write_text(TEMPLATE, encoding='utf-8')
    git('add', '.')
    assert verify.example_is_blank_default() and verify.with_a_key([EXAMPLE.name], [b'test-only-placeholder']) == []
    example.write_text(blank.replace('api_key = ""', 'api_key = "test-only-placeholder"'), encoding='utf-8')
    git('add', '.')
    example.write_text(blank, encoding='utf-8')
    assert not verify.example_is_blank_default()
    assert verify.with_a_key([EXAMPLE.name], [b'test-only-placeholder']) == [EXAMPLE.name]
    git('add', '.')
    assert verify.example_is_blank_default() and verify.with_a_key([EXAMPLE.name], [b'test-only-placeholder']) == []


def test_verify_knows_a_key_by_its_form(tmp_path, monkeypatch):
    # A new clone holds no key to compare with, and the release is checked in one.
    import verify
    monkeypatch.setattr(verify, 'ROOT', tmp_path)
    git = lambda *args: subprocess.run(['git', *args], cwd=tmp_path, check=True, capture_output=True)
    git('init', '-q')
    note = tmp_path / 'note.md'
    form = 'not1a2key' + '3x' * 11 + '9'  # 32 small letters and digits, as FRED gives out; in pieces, or this file would be reported
    for text in (f'https://example.invalid/?api_key={form}&file_type=json', f'api_key = "{form}"', form):
        note.write_text(text, encoding='utf-8')
        git('add', '.')
        note.write_text('taken out again, in the file only', encoding='utf-8')
        assert verify.with_a_key(['note.md'], []) == ['note.md'], text
        git('add', '.')
        assert verify.with_a_key(['note.md'], []) == []
        note.write_text(text, encoding='utf-8')
        assert verify.with_a_key(['note.md'], []) == ['note.md'], 'in the file, not staged'
    # A commit, a checksum and an identifier in capitals are no keys.
    note.write_text(' '.join(('93a6aaa1c4' * 4, 'b4fdbc9e' * 8, 'A1B2C3D4' * 4)), encoding='utf-8')
    git('add', '.')
    assert verify.with_a_key(['note.md'], []) == []


def test_verify_does_not_pass_what_it_cannot_read(tmp_path, monkeypatch):
    import verify
    monkeypatch.setattr(verify, 'ROOT', tmp_path)
    git = lambda *args: subprocess.run(['git', *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
    git('init', '-q')
    (tmp_path / 'note.md').write_text('nothing special', encoding='utf-8')
    git('add', '.')
    assert verify.with_a_key(['note.md'], [], tracked=['note.md']) == []
    blob = git('rev-parse', ':note.md').strip()
    lost = tmp_path / '.git' / 'objects' / blob[:2] / blob[2:]
    lost.chmod(0o600)
    lost.unlink()
    assert verify.with_a_key(['note.md'], [], tracked=['note.md']) == ['note.md']
