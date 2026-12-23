import { useEffect, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { ModalDialog, SectionHeader, SegmentedControl } from '../components/UiKit';
import type { CommunityShareItem } from '../types/ipc';

const CATEGORIES = [
  { id: '', label: '全部方案' },
  { id: 'filter', label: '掉落过滤' },
  { id: 'cn_price', label: '国服物价' },
  { id: 'patch', label: '补丁配置' },
  { id: 'build', label: 'BD 方案' },
  { id: 'regex', label: '刷图正则' },
  { id: 'formula', label: '收益公式' },
];

export function CommunityPage() {
  const { config, pushToast } = useAppStore();
  const [category, setCategory] = useState('');
  const [realmFilter, setRealmFilter] = useState('');
  const [sort, setSort] = useState<'hot' | 'newest'>('hot');
  const [query, setQuery] = useState('');
  const [items, setItems] = useState<CommunityShareItem[]>([]);
  const [loading, setLoading] = useState(false);

  // Publish modal
  const [pubOpen, setPubOpen] = useState(false);
  const [pubTitle, setPubTitle] = useState('');
  const [pubCategory, setPubCategory] = useState('filter');
  const [pubSummary, setPubSummary] = useState('');

  // Wish modal
  const [wishOpen, setWishOpen] = useState(false);
  const [wishTitle, setWishTitle] = useState('');
  const [wishDesc, setWishDesc] = useState('');

  async function loadShares() {
    setLoading(true);
    try {
      const res = await api.communityListShares({
        category: category || undefined,
        realm: realmFilter || undefined,
        sort,
        q: query.trim() || undefined,
      });
      setItems(res?.items || []);
    } catch (err: any) {
      pushToast(`加载社区广场失败：${String(err)}`, 'err');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadShares();
  }, [category, realmFilter, sort]);

  async function onAction(code: string, action: 'like' | 'import') {
    const res = await api.communityShareAction(code, action);
    if (res?.ok) {
      pushToast(res.message || (action === 'like' ? '已点赞支持！' : '已一键导入方案到本地！'), 'ok');
      if (action === 'like') {
        setItems((prev) => prev.map((i) => (i.share_code === code ? { ...i, likes: (i.likes || 0) + 1 } : i)));
      }
    } else {
      pushToast(res?.error || '操作失败，请先登录账号', 'err');
    }
  }

  async function onPublish() {
    if (!pubTitle.trim()) return;
    const res = await api.communityPublishShare({
      title: pubTitle.trim(),
      category: pubCategory,
      realm: config?.realm || 'global',
      summary: pubSummary.trim(),
      payload: {
        filter_preset_id: config?.filter_preset_id,
        filter_theme_id: config?.filter_theme_id,
        price_patch_options: config?.price_patch_options,
      },
    });
    if (res?.ok) {
      pushToast(res.message || `发布成功！分享码：${res.share_code || ''}`, 'ok');
      setPubOpen(false);
      setPubTitle('');
      setPubSummary('');
      loadShares();
    } else {
      pushToast(res?.error || '请先登录流放实验室账号后发布', 'err');
    }
  }

  async function onSubmitWish() {
    if (!wishTitle.trim()) return;
    const res = await api.wishesSubmit({
      title: wishTitle.trim(),
      description: wishDesc.trim(),
      category: 'desktop',
    });
    if (res?.ok) {
      pushToast(res.message || '功能许愿已提交，感谢共建！', 'ok');
      setWishOpen(false);
      setWishTitle('');
      setWishDesc('');
    } else {
      pushToast(res?.error || '提交许愿失败，请先登录', 'err');
    }
  }

  return (
    <div class="stage-inner">
      <SectionHeader
        title="社区共建广场"
        description="浏览并一键导入其他流放者分享的过滤、国服物价表、补丁配置、刷图正则与收益公式。"
        actions={
          <>
            <button type="button" class="btn" onClick={() => setWishOpen(true)}>
              提交功能许愿
            </button>
            <button type="button" class="btn btn-primary" onClick={() => setPubOpen(true)}>
              发布我的方案
            </button>
          </>
        }
      />

      <section class="panel" style={{ gap: 12 }}>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <input
            class="input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="搜索标题、分享码或关键词..."
            value={query}
            onInput={(e) => setQuery((e.target as HTMLInputElement).value)}
            onKeyDown={(e) => e.key === 'Enter' && loadShares()}
          />
          <SegmentedControl<'hot' | 'newest'>
            value={sort}
            onChange={setSort}
            options={[
              { value: 'hot', label: '最受欢迎' },
              { value: 'newest', label: '最新发布' },
            ]}
          />
          <select
            class="select"
            style={{ width: 130 }}
            value={realmFilter}
            onChange={(e) => setRealmFilter((e.target as HTMLSelectElement).value)}
          >
            <option value="">全区服</option>
            <option value="global">国际服</option>
            <option value="cn">腾讯国服</option>
          </select>
          <button type="button" class="btn" onClick={loadShares}>
            检索
          </button>
        </div>

        <div class="chip-row">
          {CATEGORIES.map((c) => (
            <button
              key={c.id}
              type="button"
              class={`chip ${category === c.id ? 'active' : ''}`}
              onClick={() => setCategory(c.id)}
            >
              {c.label}
            </button>
          ))}
        </div>
      </section>

      <div class="grid-2">
        {loading ? (
          <div class="notice">正在加载社区广场方案...</div>
        ) : items.length === 0 ? (
          <div class="notice">当前筛选条件下暂无公开分享方案。</div>
        ) : (
          items.map((it) => (
            <article key={it.share_code} class="panel" style={{ justifyContent: 'space-between' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8 }}>
                  <h3 style={{ margin: 0, fontSize: 15 }}>{it.title}</h3>
                  <span class="mono" style={{ fontSize: 11.5, color: 'var(--gold)' }}>{it.share_code}</span>
                </div>
                <p style={{ margin: 0, fontSize: 13, color: 'var(--text-2)', lineHeight: 1.5 }}>
                  {it.summary || '社区玩家公开共建方案。'}
                </p>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8 }}>
                <span class="tabular" style={{ fontSize: 12, color: 'var(--text-3)' }}>
                  作者 {it.author || '匿名流放者'} · {it.realm === 'cn' ? '国服' : it.realm === 'global' ? '国际服' : '双服'} · 导入 {it.imports ?? 0}
                </span>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button type="button" class="btn btn-sm" onClick={() => onAction(it.share_code, 'like')}>
                    👍 {it.likes ?? 0}
                  </button>
                  <button type="button" class="btn btn-sm btn-primary" onClick={() => onAction(it.share_code, 'import')}>
                    一键导入
                  </button>
                </div>
              </div>
            </article>
          ))
        )}
      </div>

      {pubOpen && (
        <ModalDialog
          title="发布我的方案到社区广场"
          subtitle="系统会自动剥离 POESESSID 与账号令牌等隐私字段，绝不泄露个人凭证。"
          onClose={() => setPubOpen(false)}
        >
          <div class="notice notice-cyan">
            社区公开分享提示：发布后的过滤规则、物价参数或补丁组合将对所有玩家公开可见并允许一键导入，请勿在简介中填入个人隐私信息。
          </div>
          <div class="field">
            <label class="field-label">方案标题</label>
            <input class="input" value={pubTitle} onInput={(e) => setPubTitle((e.target as HTMLInputElement).value)} placeholder="如：T16 裂隙满油 5E 极速过滤配置" />
          </div>
          <div class="field">
            <label class="field-label">方案分类</label>
            <select class="select" value={pubCategory} onChange={(e) => setPubCategory((e.target as HTMLSelectElement).value)}>
              {CATEGORIES.filter((c) => c.id).map((c) => (
                <option key={c.id} value={c.id}>{c.label}</option>
              ))}
            </select>
          </div>
          <div class="field">
            <label class="field-label">使用说明与适用场景</label>
            <textarea class="textarea" value={pubSummary} onInput={(e) => setPubSummary((e.target as HTMLTextAreaElement).value)} placeholder="简述适用 BD、区服或亮点..." />
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" class="btn" onClick={() => setPubOpen(false)}>取消</button>
            <button type="button" class="btn btn-primary" onClick={onPublish}>确认公开发布</button>
          </div>
        </ModalDialog>
      )}

      {wishOpen && (
        <ModalDialog
          title="向流放实验室许愿新功能"
          subtitle="高票提案将优先进入版本迭代排期。"
          onClose={() => setWishOpen(false)}
        >
          <div class="field">
            <label class="field-label">需求标题</label>
            <input class="input" value={wishTitle} onInput={(e) => setWishTitle((e.target as HTMLInputElement).value)} placeholder="一句话概括你最想要的功能" />
          </div>
          <div class="field">
            <label class="field-label">详细说明</label>
            <textarea class="textarea" value={wishDesc} onInput={(e) => setWishDesc((e.target as HTMLTextAreaElement).value)} placeholder="描述使用场景与期望效果..." />
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" class="btn" onClick={() => setWishOpen(false)}>取消</button>
            <button type="button" class="btn btn-primary" onClick={onSubmitWish}>提交许愿</button>
          </div>
        </ModalDialog>
      )}
    </div>
  );
}
