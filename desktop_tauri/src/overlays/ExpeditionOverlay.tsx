import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { IconClose } from '../components/Icons';
import type { ExpeditionBoardPlan } from '../types/ipc';

const CIRCLED = ['①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧'];

export function ExpeditionOverlay() {
  const [plan, setPlan] = useState<ExpeditionBoardPlan>({
    decisions: [
      {
        card_id: 'R1',
        x: 60,
        y: 80,
        w: 220,
        h: 92,
        status: 'RECOMMENDED',
        rank: 1,
        cumulative_score: 224,
        matched_loot_mods: ['符文怪物数量翻倍', '挖掘宝箱掉落物品数量提高'],
        matched_danger_mods: [],
        badge_text: '#1 ★ 最优先爆破',
        tactical_reason: '首炸吃满双高倍乘区，放大后续所有宝箱与符文怪！',
      },
      {
        card_id: 'R2',
        x: 320,
        y: 120,
        w: 220,
        h: 92,
        status: 'RECOMMENDED',
        rank: 2,
        cumulative_score: 148,
        matched_loot_mods: ['先祖秘藏日志几率提高'],
        matched_danger_mods: [],
        badge_text: '#2 优先爆破',
        tactical_reason: '第二爆叠加高价日志掉率。',
      },
      {
        card_id: 'R3',
        x: 190,
        y: 240,
        w: 220,
        h: 92,
        status: 'FORBIDDEN',
        rank: null,
        cumulative_score: -999,
        matched_loot_mods: [],
        matched_danger_mods: ['怪物免疫闪电伤害'],
        badge_text: '⛔ 避雷：免疫闪电伤害',
        tactical_reason: '命中当前 BD 禁忌标签，严禁炸到！',
      },
    ],
    safe_detonation_order: ['R1', 'R2'],
    forbidden_card_ids: ['R3'],
    placement_summary: '引爆顺序：① R1 → ② R2（已自动标红 1 个 BD 免疫避雷石碑）',
  });

  useEffect(() => {
    const unsubPromise = listenEvent<any>('expedition-result', (ev) => {
      const next = ev?.plan ?? ev;
      if (next && Array.isArray(next.decisions)) {
        setPlan(next);
      }
    });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('expedition_overlay');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      unsubPromise.then((u) => u());
    };
  }, []);

  return (
    <div class="expedition-canvas">
      {/* Top Compact Instruction Banner */}
      <div
        data-tauri-drag-region
        style={{
          position: 'fixed',
          top: 12,
          left: '50%',
          transform: 'translateX(-50%)',
          zIndex: 20,
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          padding: '7px 14px',
          borderRadius: 999,
          background: 'rgba(11, 13, 18, 0.92)',
          border: '1px solid var(--border-gold)',
          fontSize: 13,
        }}
      >
        <strong style={{ color: 'var(--gold)' }}>先祖炸坟最优顺序 (Alt+F)</strong>
        <span style={{ color: 'var(--text-2)' }}>{plan.placement_summary}</span>
        <button
          type="button"
          class="btn btn-sm"
          onClick={() => api.hideOverlayWindow('expedition_overlay')}
        >
          <IconClose size={12} /> Esc 关闭
        </button>
      </div>

      {/* Positioned Remnant Decision Pins */}
      {plan.decisions.map((d, idx) => {
        const isForbidden = d.status === 'FORBIDDEN';
        const isCaution = d.status === 'CAUTION';
        const cls = isForbidden ? 'forbidden' : isCaution ? 'caution' : 'recommended';
        const rankNum = d.rank ? CIRCLED[d.rank - 1] || `#${d.rank}` : '⛔';
        return (
          <div
            key={`${d.card_id}_${idx}`}
            class={`exp-pin ${cls}`}
            style={{
              left: `${Math.max(12, Math.min(d.x, window.innerWidth - 256))}px`,
              top: `${Math.max(60, Math.min(d.y, window.innerHeight - 130))}px`,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', marginBottom: 4 }}>
              {!isForbidden ? (
                <span class="exp-rank-bubble">{rankNum}</span>
              ) : (
                <span style={{ color: 'var(--crimson)', fontWeight: 800, marginRight: 6 }}>⛔ 避雷</span>
              )}
              <strong style={{ fontSize: 13, color: isForbidden ? '#fecaca' : 'var(--gold-bright)' }}>
                {isForbidden ? d.matched_danger_mods.join(' / ') || '禁忌免疫' : d.rank === 1 ? '最优先首炸' : `第 ${d.rank} 顺位`}
              </strong>
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--text-2)', lineHeight: 1.4 }}>
              {d.matched_loot_mods.length > 0 && (
                <div style={{ color: 'var(--emerald)' }}>★ {d.matched_loot_mods.join(' · ')}</div>
              )}
              <div>{d.tactical_reason}</div>
            </div>
          </div>
        );
      })}

      {/* Bottom-Right Rune Synergy Card */}
      <div
        style={{
          position: 'fixed',
          right: 16,
          bottom: 16,
          width: 300,
          padding: 13,
          borderRadius: 12,
          background: 'rgba(13, 16, 24, 0.94)',
          border: '1px solid var(--border-gold)',
          fontSize: 12.5,
          display: 'flex',
          flexDirection: 'column',
          gap: 6,
        }}
      >
        <div style={{ fontWeight: 700, color: 'var(--gold)' }}>33 枚符文协同速查卡</div>
        <div style={{ color: 'var(--emerald)' }}>S 级必连：强化 → 掉宝 → 升稀 / 词缀 / 重生</div>
        <div style={{ color: 'var(--crimson)' }}>高危陷阱：死爆 + 加速 + 破防 / 腐血 + 反诅</div>
        <div style={{ color: 'var(--text-2)' }}>海岛≥4坑或天陨荒原推荐上「奥杜尔之传说」；BOSS 岛禁上！</div>
      </div>
    </div>
  );
}
