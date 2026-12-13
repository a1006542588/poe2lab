"""在隔离目录生成新版图鉴及索引。线上发布由独立的受限步骤执行。"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
STATE = Path('/var/lib/poe2-refresh')
META = Path('passive_tree/raw_tree_cn.meta.json')
STEPS = ('mods fetch', 'mods build', 'uniques fetch', 'uniques build', 'details',
         'gems fetch', 'gems build', 'gem_details fetch', 'gem_details build',
         'bases', 'crafting', 'ascendancies', 'vaal_enchants', 'emotions', 'keywords')


def version(value):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', value):
        raise ValueError('版本号无效')
    return tuple(map(int, value.split('.')))


def local_version(output):
    return json.loads((output / META).read_text(encoding='utf-8'))['version']


def upstream_version():
    from tools.scrapers.tree import PAGE_URL, fetch_text, parse_version_from_js
    page = fetch_text(PAGE_URL)
    match = re.search(r'src="([^"]*passive-skill-tree-canvas[^"]*?\.js)"', page)
    if not match:
        raise RuntimeError('找不到版本信息，保留现有数据')
    url = urljoin(PAGE_URL, match.group(1))
    parsed = urlparse(url)
    if parsed.netloc not in ('poe2db.tw', 'cdn.poe2db.tw') or parsed.scheme != 'https':
        raise ValueError('未知版本来源')
    return parse_version_from_js(fetch_text(url))


def validate(old, new, target):
    if local_version(new) != target:
        raise ValueError('下载的天赋树与目标版本不一致')
    files = [old / 'poe2_mods.jsonl', *old.glob('*/poe2_*.jsonl')]
    if not files[0].is_file():
        raise ValueError('旧数据基线不存在')
    for path in files:
        candidate = new / path.relative_to(old)
        with path.open(encoding='utf-8') as stream:
            baseline = sum(1 for line in stream if line.strip())
        with candidate.open(encoding='utf-8') as stream:
            count = sum(1 for line in stream if line.strip() and isinstance(json.loads(line), dict))
        if not count or count < baseline * 0.9:
            raise ValueError(f'{path.name} 数据量异常：{baseline} -> {count}')


def build(work, target):
    out = work / 'output'
    # 保留人工攻略、标签和图片；不复用旧版抓取缓存和结构化图鉴。
    shutil.copytree(ROOT / 'output', out, symlinks=True,
                    ignore=shutil.ignore_patterns('poe2_*.jsonl', 'raw_tree_cn*', 'poe2_passive_*.json'))
    for folder in [out, *out.rglob('*')]:
        if folder.is_symlink():
            raise ValueError('数据目录不支持符号链接')
        if folder.is_dir():
            folder.chmod(0o700)
    for package in ('engine', 'server', 'tools'):
        shutil.copytree(ROOT / package, work / package, ignore=shutil.ignore_patterns('__pycache__'))
    (work / 'data').mkdir()

    def run(*args):
        subprocess.run([sys.executable, '-B', *args], cwd=work, check=True, timeout=2700)

    run('-m', 'tools.scrapers.tree', '--version', target, '--force')
    for step in STEPS:
        name, *args = step.split()
        run('-m', f'tools.scrapers.{name}', *args)
    validate(ROOT / 'output', out, target)
    run('-m', 'tools.data_health')
    run('-c', 'from server.rag_engine import build_rag_index; '
               'stats = build_rag_index(); assert stats["total_chunks"] >= 15000')


def update(*, dry=False, force=False):
    candidate = STATE / 'candidate'
    if not dry and candidate.exists():
        print('重试上次延后的发布')
        return
    current, target = local_version(ROOT / 'output'), upstream_version()
    print(f'本站 {current} / PoE2DB {target}', flush=True)
    newer = version(target) > version(current)
    if dry or not (newer or (force and version(target) == version(current))):
        return
    if os.geteuid() == 0:
        raise RuntimeError('请使用普通服务账号执行抓取')
    with tempfile.TemporaryDirectory(dir=STATE, prefix='work-') as tmp:
        work = Path(tmp)
        build(work, target)
        work.rename(candidate)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true', help='只检查版本')
    parser.add_argument('--force', action='store_true', help='同版本也重新抓取')
    args = parser.parse_args()
    update(dry=args.dry_run, force=args.force)


if __name__ == '__main__':
    main()
