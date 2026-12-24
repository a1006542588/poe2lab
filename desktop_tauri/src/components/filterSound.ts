export type VoiceCue = { id: string; label: string; category: string; tier: string };
export type Clip = { pack: string; cue: string; volume: number };
export type PlaybackState = 'idle' | 'loading' | 'playing' | 'error';
type Loaded = { pack_id: string; cue_id: string; data_url: string };

export const categories: Record<string, string> = {
  currency: '通货', unique: '暗金', omen: '预兆', jewel: '珠宝', gem: '宝石',
  atlas: '异界', crafting: '做装', exceptional: '卓越', gear: '装备',
  league: '赛季机制', trial: '试炼', misc: '其他',
};

export function voiceCues(manifest: any): VoiceCue[] {
  return Object.entries(manifest?.cues ?? {}).flatMap(([id, raw]) => {
    const row = raw as any;
    if (!/^poe2lab_[a-z0-9_]+$/.test(id) || row?.file !== `${id}.mp3` || !row.label_cn) return [];
    return [{ id, label: String(row.label_cn), category: row.category, tier: row.tier }];
  });
}

export function searchCues(cues: VoiceCue[], category: string, query: string) {
  const q = query.trim().toLowerCase();
  return cues.filter(c => (!category || c.category === category)
    && `${c.label} ${c.id} ${categories[c.category]} ${c.tier}`.toLowerCase().includes(q));
}

// Never open arbitrary paths from imported filters. The IPC checks both
// identifiers against its own catalogue before reading a bundled MP3.
export function simulatedClip(sound: string | undefined, packs: string[]): Clip | null {
  const match = /^CustomAlertSound(?:Optional)?\s+"?PoE2Lab_([a-z0-9_]+)[/\\](poe2lab_[a-z0-9_]+)\.mp3"?\s+(\d{1,3})$/.exec(sound?.trim() || '');
  if (!match || !packs.includes(match[1]) || +match[3] > 300 || +match[3] === 0) return null;
  return { pack: match[1], cue: match[2], volume: +match[3] };
}

/** One active player for the whole window. A cancelled, delayed IPC response
 * must never restart audio or stop a newer selection. */
export function createAuditionPlayer(
  load: (pack: string, cue: string) => Promise<Loaded>,
  makeAudio: (url: string) => HTMLAudioElement = url => new Audio(url),
) {
  let active: (() => void) | undefined;
  return (clip: Clip, notify: (state: PlaybackState, reason?: string) => void) => {
    active?.();
    let audio: HTMLAudioElement | undefined;
    let level = Math.min(300, Math.max(0, clip.volume)) / 300;
    const finish = (error?: string) => {
      if (active !== stop) return;
      active = undefined;
      if (audio) {
        audio.onended = audio.onerror = null;
        audio.pause();
        audio = undefined;
      }
      if (error) notify('error', error);
      else notify('idle');
    };
    const stop = () => finish();
    const setVolume = (value: number) => {
      level = Math.min(300, Math.max(0, value)) / 300;
      if (!level) stop();
      else if (audio) audio.volume = level;
    };
    active = stop;
    async function play() {
      if (!level) return finish('音量为 0，请先调高音量。');
      notify('loading');
      try {
        const data = await load(clip.pack, clip.cue);
        if (active !== stop) return;
        if (data.pack_id !== clip.pack || data.cue_id !== clip.cue ||
            !/^data:audio\/mpeg;base64,[a-zA-Z0-9+/]+=*$/.test(data.data_url)) {
          return finish('音频与选择不符或文件损坏，请检查语音包。');
        }
        audio = makeAudio(data.data_url);
        audio.volume = level;
        audio.onended = stop;
        audio.onerror = () => finish('播放失败，请检查音频文件和输出设备。');
        await audio.play();
        if (active === stop) notify('playing');
      } catch (err) {
        finish(`试听失败：${err instanceof Error ? err.message : String(err)}`);
      }
    }
    void play();
    return { stop, setVolume };
  };
}
