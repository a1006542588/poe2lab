import { useEffect, useRef, useState } from 'preact/hooks';
import { api, VOICE_PACKS_DEFAULT } from '../api/tauri';
import type { TierAppearance } from '../types/ipc';
import {
  categories, createAuditionPlayer, searchCues, simulatedClip, voiceCues,
  type Clip, type PlaybackState, type VoiceCue,
} from './filterSound';

const play = createAuditionPlayer(api.filterAuditionVoiceCue);

function Audition({ clip, label = '试听' }: { clip: Clip; label?: string }) {
  const [status, setStatus] = useState<PlaybackState>('idle');
  const [error, setError] = useState('');
  const player = useRef<ReturnType<typeof play>>();
  useEffect(() => {
    setError('');
    return () => player.current?.stop();
  }, [clip.pack, clip.cue]);
  useEffect(() => { player.current?.setVolume(clip.volume); }, [clip.volume]);
  const busy = status === 'loading' || status === 'playing';
  return <>
    <button type="button" class="btn btn-sm" disabled={!clip.cue || !clip.volume}
      onClick={() => {
        if (busy) return player.current?.stop();
        player.current = play(clip, (state, reason) => {
          setStatus(state);
          setError(reason || '');
        });
      }}>{busy ? (status === 'loading' ? '取消试听' : '停止试听') : label}</button>
    {error && <span role="alert" style={{ color: 'var(--danger)', flexBasis: '100%' }}>{error}</span>}
  </>;
}

export function SimulatedSound({ sound }: { sound?: string }) {
  if (!sound) return <span>无提示音</span>;
  if (!sound.startsWith('Custom')) return <span>{sound}（仅游戏内播放）</span>;
  const clip = simulatedClip(sound, VOICE_PACKS_DEFAULT.map(pack => pack.id));
  if (!clip) return <span>非本地语音或已静音，未试听</span>;
  return <Audition clip={clip} label="试听本次命中" />;
}

type Props = {
  pack: string; volume: number;
  onPack: (id: string) => void; onVolume: (volume: number) => void;
  tier: TierAppearance; tierKey: string; onTier: (patch: Partial<TierAppearance>) => void;
};
type Catalog = { cues: VoiceCue[]; samples: Record<string, string | null> };
let catalog: Promise<Catalog> | undefined;
function getCatalog() {
  return catalog ??= api.filterGetMetadata().then(meta => {
    const cues = voiceCues(meta.voice_manifest);
    if (!cues.length) throw new Error('请在桌面客户端加载语音包。');
    return { cues, samples: Object.fromEntries(meta.tiers.map((t: any) => [t.id, t.default_cue])) };
  }).catch(err => { catalog = undefined; throw err; });
}

export function FilterSoundPicker({ pack, volume, onPack, onVolume, tier, tierKey, onTier }: Props) {
  const [data, setData] = useState<Catalog>();
  const [error, setError] = useState('');
  const [category, setCategory] = useState('');
  const [query, setQuery] = useState('');
  const [candidate, setCandidate] = useState('');
  const choice = tier.sound_choice || 'auto';
  const isVoice = VOICE_PACKS_DEFAULT.some(p => p.id === pack);
  const voice = tier.sound_pack || pack;
  const selected = data?.cues.find(c => c.id === choice);
  const results = searchCues(data?.cues || [], category, query);
  const preferred = candidate || selected?.id || data?.samples[tierKey];
  const cue = results.find(c => c.id === preferred) || results[0];
  useEffect(() => {
    let live = true;
    getCatalog().then(value => { if (live) setData(value); })
      .catch(err => { if (live) setError(String(err)); });
    return () => { live = false; };
  }, []);
  useEffect(() => {
    setCandidate('');
    setQuery('');
    setCategory('');
  }, [tierKey, choice]);
  const builtin = pack === 'builtin' || choice === 'builtin';
  const builtInId = choice === 'none' ? 0 : tier.builtin_sound_id ?? 0;
  return <div class="field" style={{ gap: 8, minWidth: 0 }}>
    <label class="field-label">全局音效
      <select class="select" style={{ width: '65%' }} value={pack} onChange={e => onPack(e.currentTarget.value)}>
        {VOICE_PACKS_DEFAULT.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        <option value="builtin">游戏内置音效</option>
        <option value="none">全部静音</option>
      </select>
    </label>
    {pack === 'none' ? <p class="panel-sub">所有档位已静音，原有分档选择会保留。</p> : <>
      <label class="field-label">音量 {volume} / 300
        <input class="range" type="range" style={{ width: '65%' }} min={0} max={300} value={volume}
          onInput={e => onVolume(Number(e.currentTarget.value))} />
      </label>
      {!volume && <p class="panel-sub">音量为 0，试听和安装后的提示音均关闭。</p>}
      {isVoice && <>
        <label class="field-label">本档音色
          <select class="select" style={{ width: '65%' }} value={tier.sound_pack || ''}
            onChange={e => onTier({ sound_pack: e.currentTarget.value })}>
            <option value="">跟随全局音色</option>
            {VOICE_PACKS_DEFAULT.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label class="field-label">本档提示音
          <select class="select" style={{ width: '65%' }} value={choice} onChange={e => {
            const sound_choice = e.currentTarget.value;
            onTier(sound_choice === 'builtin'
              ? { sound_choice, builtin_sound_id: tier.builtin_sound_id || 1 } : { sound_choice });
          }}>
            <option value="auto">自动匹配掉落</option>
            <option value="none">本档静音</option>
            <option value="builtin">游戏内置音效</option>
            {choice.startsWith('poe2lab_') &&
              <option value={choice}>指定 · {selected?.label || '请重新选择语句'}</option>}
          </select>
        </label>
        {data ? <>
          <div class="chip-row">
            <select class="select" style={{ flex: 1, minWidth: 105 }} aria-label="试听分类" value={category}
              onChange={e => { setCategory(e.currentTarget.value); setCandidate(''); }}>
              <option value="">全部 {data.cues.length} 条</option>
              {Object.entries(categories).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
            <input type="search" class="input" aria-label="搜索试听语句" placeholder="搜索语句，如神圣石"
              value={query} style={{ flex: 1.5, minWidth: 125 }}
              onInput={e => { setQuery(e.currentTarget.value); setCandidate(''); }} />
          </div>
          <div class="chip-row">
            <select class="select" aria-label="试听语句" style={{ minWidth: 112, flex: 1 }}
              value={cue?.id || ''} disabled={!cue} onChange={e => setCandidate(e.currentTarget.value)}>
              {!cue && <option value="">没有匹配语句</option>}
              {results.map(c => <option key={c.id} value={c.id}>{c.label} · {c.tier}</option>)}
            </select>
            <Audition key={tierKey} clip={{ pack: voice, cue: cue?.id || '', volume }} />
            <button type="button" class="btn btn-sm" disabled={!cue || cue.id === choice}
              onClick={() => cue && onTier({ sound_choice: cue.id })}>
              {cue?.id === choice ? '本档已选' : '本档用此句'}
            </button>
          </div>
          <p class="panel-sub">试听不改变分档设置。指定语句后，本档所有提示都用这一句。
            {choice === 'auto' && '自动模式按实际命中规则播报。'}</p>
        </> : <p class="panel-sub" role="status">{error || '正在读取本地语音目录…'}</p>}
      </>}
      {builtin && <>
        <label class="field-label">本档内置音效
          <select class="select" style={{ width: '65%' }} value={builtInId}
            onChange={e => {
              const id = Number(e.currentTarget.value);
              onTier({ builtin_sound_id: id || null, sound_choice: id ? 'builtin' : 'none' });
            }}>
            <option value={0}>本档静音</option>
            {Array.from({ length: 16 }, (_, i) => <option key={i} value={i + 1}>游戏音效 {i + 1}</option>)}
          </select>
        </label>
        <p class="panel-sub">游戏内置音效仅在游戏中播放。选择语音包可在安装前试听录音。</p>
      </>}
    </>}
  </div>;
}
