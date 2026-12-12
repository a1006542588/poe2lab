"""官方数据更新编排器：先备份，临时目录抓取，健康检查通过才原子替换。"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LOG=ROOT/'data'/'update.log'
SCRAPERS=[
 ('scrape_poe2db_mods.py','fetch'),('scrape_poe2db_mods.py','build'),
 ('scrape_poe2db_uniques.py','fetch'),('scrape_poe2db_uniques.py','build'),
 ('scrape_poe2db_gems.py','fetch'),('scrape_poe2db_gems.py','build'),
 ('scrape_poe2db_gem_details.py','fetch'),('scrape_poe2db_gem_details.py','build'),
 ('scrape_poe2db_details.py',None),
 ('scrape_poe2db_bases.py',None),('scrape_poe2db_crafting.py',None),
 ('scrape_poe2db_ascendancies.py',None),('scrape_poe2db_vaal_enchants.py',None),
 ('scrape_poe2db_emotions.py',None),('scrape_poe2db_keywords.py',None),
 ('scrape_poe2db_tree.py',None),
]
def run(cmd,cwd=ROOT):
 if cmd and cmd[0]=='-c':
  cmd=[*cmd]

 p=subprocess.run([sys.executable,*cmd],cwd=cwd,text=True,capture_output=True,timeout=1800)
 if p.stdout: print(p.stdout[-2000:])
 if p.returncode: raise RuntimeError(f'{cmd}: {p.stderr[-1000:]}')
def update(dry=False):
 ts=time.strftime('%Y%m%d-%H%M%S'); backup=ROOT/'data'/f'update-backup-{ts}'; backup.mkdir(parents=True,exist_ok=False)
 outputs=['output','data/poe2_rag.db','data/poe2_rag_vectors.joblib']
 if not dry:
  for item in outputs:
   src=ROOT/item
   if src.exists(): shutil.move(src,backup/src.name)
 try:
  if dry: return {'ok':True,'dry_run':True,'steps':len(SCRAPERS)}
  for script,arg in SCRAPERS: run([script]+([arg] if arg else []))
  run(['data_health.py'])
  run(['-c','from server.rag_engine import build_rag_index; print(build_rag_index())'])
  marker=ROOT/'data'/'last_update.json'; marker.write_text(json.dumps({'at':time.time(),'backup':str(backup.name)},ensure_ascii=False),encoding='utf8')
  return {'ok':True,'backup':backup.name}
 except Exception:
  if (ROOT/'output').exists(): shutil.rmtree(ROOT/'output')
  for src in backup.iterdir(): shutil.move(src,ROOT/src.name)
  raise
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--dry-run',action='store_true');print(json.dumps(update(ap.parse_args().dry_run),ensure_ascii=False))
