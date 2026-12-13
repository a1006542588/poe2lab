import json
from pathlib import Path

import pytest

from tools import refresh as update_data
from deploy import publish_data


def test_skip_same_version_and_retry_deferred(tmp_path, monkeypatch):
    monkeypatch.setattr(update_data, 'STATE', tmp_path)
    monkeypatch.setattr(update_data, 'local_version', lambda _: '1.0')
    monkeypatch.setattr(update_data, 'upstream_version', lambda: '1.0')
    monkeypatch.setattr(update_data, 'build', lambda *_: pytest.fail('unnecessary rebuild'))
    update_data.update()
    (tmp_path / 'candidate').mkdir()
    monkeypatch.setattr(update_data, 'upstream_version', lambda: pytest.fail('already downloaded'))
    update_data.update()


def test_reject_truncated_atlas(tmp_path):
    for name, n in [('old', 100), ('new', 89)]:
        root = tmp_path / name
        (root / update_data.META).parent.mkdir(parents=True)
        (root / update_data.META).write_text(json.dumps({'version': '1.1'}))
        (root / 'poe2_mods.jsonl').write_text('{}\n' * n)
    with pytest.raises(ValueError, match='100 -> 89'):
        update_data.validate(tmp_path / 'old', tmp_path / 'new', '1.1')


def test_failed_health_restores_index_and_atlas(tmp_path, monkeypatch):
    live, ready, previous = (tmp_path / key for key in ('live', 'ready', 'previous'))
    monkeypatch.setattr(publish_data, 'ROOT', live)
    actions = []
    monkeypatch.setattr(publish_data, 'service', actions.append)
    results = iter([False, True])
    monkeypatch.setattr(publish_data, 'healthy', lambda: next(results))
    files = [Path('data/poe2_rag.db'), Path('output/poe2_mods.jsonl'), Path('output/new.png')]
    for root in (live, ready):
        for rel in files:
            (root / rel).parent.mkdir(exist_ok=True, parents=True)
            (root / rel).write_text(root.name)
    (live / files[-1]).unlink()
    wal = live / 'data/poe2_rag.db-wal'
    wal.write_text('original')
    accounts = live / 'data/poe2_foundry.db'
    accounts.write_text('untouched')
    with pytest.raises(RuntimeError, match='切换后'):
        publish_data.activate(ready, previous, files)
    assert actions == ['stop', 'start', 'stop', 'start']
    assert wal.read_text() == 'original' and accounts.read_text() == 'untouched'
    assert not (live / files[-1]).exists()
    assert all((live / rel).read_text() == 'live' for rel in files[:-1])
