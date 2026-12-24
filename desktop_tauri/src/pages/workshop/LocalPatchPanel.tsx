import { useState } from 'preact/hooks';
import { api, isTauriRuntime, type LocalPatchCatalog } from '../../api/tauri';
import type { RunPatch } from '../../components/PatchConfirmation';

interface Props {
  gameDir: string;
  stage: string;
  runPatch: RunPatch;
}

function localError(error: unknown, fallback: string) {
  // IPC returns display-safe messages. Suppress raw native errors containing filesystem paths.
  return typeof error === 'string' && error && !/[\\]|[a-z]:\//i.test(error) ? error : fallback;
}

export function LocalPatchPanel({ gameDir, stage, runPatch }: Props) {
  const [source, setSource] = useState<{ root: string; catalog: LocalPatchCatalog } | null>(null);
  const [ids, setIds] = useState<string[]>([]);
  const [scanning, setScanning] = useState(false);
  const [installing, setInstalling] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const catalog = source?.catalog;
  const busy = scanning || installing || !!stage;
  const wholeBundle = catalog?.packages.some((pkg) => pkg.kinds.includes('整包') && ids.includes(pkg.id));

  async function scan(zip: boolean) {
    setScanning(true);
    try {
      const root = zip
        ? await api.pickFile('选择补丁 ZIP 文件', ['zip'])
        : await api.pickDirectory('选择本地补丁目录');
      if (!root) return;
      setSource(null);
      setIds([]);
      setNotice(null);
      const result = await api.patchScanLocal(root);
      if (!Array.isArray(result?.packages)) throw new Error();
      setSource({ root, catalog: result });
    } catch (error) {
      setNotice({ ok: false, text: localError(error, '扫描失败，请检查文件读取权限，或只选择一个已解压的补丁目录。') });
    } finally {
      setScanning(false);
    }
  }

  function toggle(id: string) {
    setNotice(null);
    setIds((prev) => prev.includes(id) ? prev.filter((key) => key !== id) : [...prev, id]);
  }

  async function install() {
    if (!source || !ids.length || !gameDir || busy) return;
    setNotice(null);
    setInstalling(true);
    try {
      const result = await runPatch(`本地补丁 · 已选 ${ids.length} 组`, (token) =>
        api.patchApplyLocal(gameDir, source.root, ids, token),
      );
      if (!result) return;
      setNotice({ ok: result.ok, text: result.error || result.message || (result.ok ? '本地补丁已安装。' : '安装已停止，请重新扫描。') });
    } catch (error) {
      const text = localError(error, '检查或安装失败。请先关闭游戏、体检游戏目录，再重新扫描本地补丁。');
      setNotice({ ok: text.startsWith('兼容：'), text });
    } finally {
      setInstalling(false);
    }
  }

  return (
    <section class="panel panel-gold">
      <div class="panel-head">
        <div>
          <h3 class="panel-title">本地补丁</h3>
          <p class="panel-sub">建议先安装内置方案，再导入本地补丁，避免重建方案时移除已导入的资源。</p>
          <p class="panel-sub">扫描只读取文件，安装前会检查兼容性。还原包不作为功能补丁导入。</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button type="button" class="btn" disabled={busy || !isTauriRuntime()} onClick={() => scan(true)}>选择 ZIP</button>
          <button type="button" class="btn btn-cyan" disabled={busy || !isTauriRuntime()} onClick={() => scan(false)}>
            {scanning ? '正在扫描…' : catalog ? '重新选择目录' : '选择补丁目录'}
          </button>
        </div>
      </div>
      {!isTauriRuntime() && <div class="notice">请使用桌面客户端读取本地补丁。</div>}
      {catalog && (
        <>
          <div class="panel-sub">
            已识别 {catalog.packages.length} 组
            {catalog.skipped_bundles > 0 && ` · 跳过 ${catalog.skipped_bundles} 个还原包或不支持的整包`}
            {catalog.skipped_invalid > 0 && ` · 跳过 ${catalog.skipped_invalid} 组异常资源`}
            {catalog.skipped_archives > 0 && ` · 跳过 ${catalog.skipped_archives} 个压缩包，可尝试解压后重扫`}
          </div>
          {catalog.packages.length === 0 ? (
            <div class="notice notice-warn">未发现可安装的游戏资源。请保留补丁的原始目录结构后重试。</div>
          ) : (
            <>
              {catalog.packages.some((p) => p.kinds.includes('整包')) && (
                <div class="notice notice-cyan">整包需单独选择，只提取支持的资源，不使用整包索引。实际写入数量以预检为准。</div>
              )}
              <div class="grid-3" style={{ gap: 8, maxHeight: 260, overflowY: 'auto' }}>
                {catalog.packages.map((pkg) => {
                  const position = ids.indexOf(pkg.id);
                  const exclusive = position < 0 && ids.length > 0 && (wholeBundle || pkg.kinds.includes('整包') || ids.length >= 64);
                  return (
                    <label class={`choice-tile ${position >= 0 ? 'selected' : ''}`} key={pkg.id}
                      style={exclusive ? { opacity: 0.5, cursor: 'not-allowed' } : undefined}>
                      <div class="choice-title">
                        <span>
                          <input type="checkbox" disabled={busy || exclusive} checked={position >= 0} onChange={() => toggle(pkg.id)} />
                          {' '}{pkg.label}
                        </span>
                        {position >= 0 && <span style={{ color: 'var(--gold)' }}>#{position + 1}</span>}
                      </div>
                      <div class="choice-desc">
                        {pkg.kinds.join(' / ')} · {pkg.file_count} 项 · {pkg.bytes < 1048576
                          ? `${Math.ceil(pkg.bytes / 1024)} KB` : `${(pkg.bytes / 1048576).toFixed(1)} MB`}
                      </div>
                    </label>
                  );
                })}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
                <span class="panel-sub" style={{ flex: 1 }}>
                  已选 {ids.length} 组 · {wholeBundle ? '请清空选择后切换补丁。' : '最多选 64 组，同一路径以最后勾选的内容为准。'}
                </span>
                <button class="btn btn-sm btn-ghost" type="button" disabled={!ids.length || busy} onClick={() => { setIds([]); setNotice(null); }}>清空选择</button>
                <button class="btn btn-primary" type="button" disabled={!gameDir || !ids.length || busy} onClick={install}>
                  {installing && stage ? stage : '检查并安装所选补丁'}
                </button>
              </div>
              {!gameDir && <div class="notice notice-warn">请先在设置中选择当前区服的游戏目录。</div>}
            </>
          )}
        </>
      )}
      {notice && <div role="status" class={`notice ${notice.ok ? 'notice-ok' : 'notice-danger'}`}>{notice.text}</div>}
    </section>
  );
}
