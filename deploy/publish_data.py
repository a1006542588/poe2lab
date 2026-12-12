"""Publish validated atlas data only. Invoked by systemd, never imports staged Python."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sqlite3
import re
import subprocess
import tempfile
import time
import urllib.request

ROOT = Path('/opt/poe2-foundry')
CANDIDATE = Path('/var/lib/poe2-refresh/candidate')
ARCHIVE = Path('/var/backups/poe2lab-atlas')
SERVICE = 'poe2-foundry.service'
RAG = ('poe2_rag.db', 'poe2_rag_vectors.joblib')
FOLDERS = ('ascendancies', 'bases', 'crafting', 'keywords', 'liquid_emotions', 'passive_tree', 'skills', 'uniques')
ATLAS = ('poe2_mods', 'passive_tree/poe2_passives', 'keywords/poe2_keywords', 'crafting/poe2_crafting',
         'bases/poe2_bases', 'bases/poe2_vaal_enchants', 'liquid_emotions/poe2_anoints',
         'liquid_emotions/poe2_emotions', 'uniques/poe2_uniques', 'skills/poe2_skills',
         'ascendancies/poe2_ascendancies')


def tree_version(site):
    meta = site / 'output/passive_tree/raw_tree_cn.meta.json'
    value = json.loads(meta.read_text(encoding='utf-8'))['version']
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', value):
        raise ValueError('版本号无效')
    return tuple(map(int, value.split('.')))


def service(action):
    subprocess.run(['/usr/bin/systemctl', action, SERVICE], check=True, timeout=90)


def healthy():
    for _ in range(45):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=2) as r:
                result = json.load(r)
            if result.get('ok') and result.get('rag_chunks', 0) >= 15000:
                return True
        except (OSError, ValueError):
            pass
        time.sleep(1)
    return False


def busy():
    with sqlite3.connect(f'file:{ROOT}/data/poe2_foundry.db?mode=ro', uri=True) as db:
        return bool(db.execute("SELECT 1 FROM ai_budget_holds WHERE expires_at > datetime('now') LIMIT 1").fetchone())


def prepare(stage, ready):
    # No source code, DB accounts, user tags, wiki, overrides or custom docs in the allowlist.
    for item in stage.rglob('*'):
        if item.is_symlink() or not (item.is_file() or item.is_dir()):
            raise ValueError('候选数据存在非普通文件')
    out = stage / 'output'
    if tree_version(stage) < tree_version(ROOT):
        raise ValueError('拒绝覆盖较新的线上数据')
    if any((stage / 'data' / ('poe2_rag.db' + ext)).exists() for ext in ('-wal', '-journal')):
        raise ValueError('候选索引尚未完成写入')
    files = {Path('output') / (name + '.jsonl') for name in ATLAS}
    for name in ('poe2_passive_graph.json', 'poe2_passive_atlas.json', 'raw_tree_cn.json', 'raw_tree_cn.meta.json'):
        files.add(Path('output/passive_tree') / name)
    for folder in FOLDERS:
        for p in (out / folder).rglob('*'):
            if p.is_file() and p.suffix.lower() in ('.webp', '.png', '.jpg', '.jpeg'):
                rel = p.relative_to(stage)
                if (ROOT / rel).parent.is_dir():
                    files.add(rel)
    files.update(Path('data') / name for name in RAG)
    for rel in sorted(files):
        src = stage / rel
        if (ROOT / rel).parent.resolve(strict=True) != (ROOT / rel).parent:
            raise ValueError('目标目录不允许使用符号链接')
        if not src.is_file() or not src.stat().st_size or src.stat().st_nlink != 1:
            raise ValueError(f'缺少有效文件 {rel}')
        dst = ready / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        if rel.parts[0] == 'data':
            dst.chmod(0o600)
            shutil.chown(dst, user='poe2lab', group='poe2lab')
        else:
            dst.chmod(0o644)
    return sorted(files)


def activate(ready, previous, files):
    # Stop before switching the SQLite DB and its sidecars. Leave the account DB alone.
    changes = []
    service('stop')
    try:
        for rel in [Path('data/poe2_rag.db' + ext) for ext in ('-wal', '-shm', '-journal')] + files:
            old = previous / rel
            dst = ROOT / rel
            if dst.is_symlink():
                raise ValueError('目标文件不允许使用符号链接')
            if dst.exists():
                old.parent.mkdir(parents=True, exist_ok=True)
                dst.replace(old)
            changes.append(rel)
            if (ready / rel).is_file():
                (ready / rel).replace(dst)
        service('start')
        if not healthy():
            raise RuntimeError('切换后健康检查失败')
    except BaseException:
        service('stop')
        for rel in reversed(changes):
            dst, old = ROOT / rel, previous / rel
            if old.exists():
                old.replace(dst)
            else:
                dst.unlink(missing_ok=True)
        service('start')
        if not healthy():
            raise RuntimeError('回滚后健康检查失败，请检查服务日志')
        raise


def publish():
    if CANDIDATE.is_symlink():
        raise ValueError('无效候选目录')
    if not CANDIDATE.exists():
        return
    if busy():
        print('有 AI 任务进行中，候选数据保留到下次检查')
        return
    ARCHIVE.mkdir(mode=0o700, exist_ok=True)
    if len({p.stat().st_dev for p in (ARCHIVE, ROOT / 'data', ROOT / 'output', CANDIDATE)}) != 1:
        raise RuntimeError('发布和回滚目录必须位于同一文件系统')
    batch = Path(tempfile.mkdtemp(dir=ARCHIVE, prefix='release-' + time.strftime('%Y%m%d-%H%M%S-')))
    stage = batch / 'candidate'
    CANDIDATE.rename(stage)
    if stage.is_symlink() or not stage.is_dir():
        raise ValueError('无效候选目录')
    ready = batch / 'ready'
    files = prepare(stage, ready)
    if busy():
        stage.rename(CANDIDATE)
        shutil.rmtree(ready)
        return
    activate(ready, batch / 'previous', files)
    shutil.rmtree(stage)
    print('图鉴已发布，旧版本备份：', batch / 'previous')


if __name__ == '__main__':
    publish()
