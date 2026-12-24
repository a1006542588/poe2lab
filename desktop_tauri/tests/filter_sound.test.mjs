import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { setImmediate as settle } from 'node:timers/promises';
import { categories, createAuditionPlayer, searchCues, simulatedClip, voiceCues } from '../src/components/filterSound.ts';
import { pinEdits, switchTheme } from '../src/pages/workshop/filterPreferences.ts';

const directory = new URL('../src-tauri/resources/voice_packs/', import.meta.url);
const manifest = JSON.parse(readFileSync(new URL('voice_packs_manifest.json', directory), 'utf8'));
const packs = manifest.packs.map(p => p.id);
const cues = voiceCues(manifest);
const sample = { pack: packs[0], cue: 'poe2lab_divine', volume: 150 };
const load = async (pack, cue) => ({
  pack_id: pack, cue_id: cue,
  data_url: 'data:audio/mpeg;base64,' + readFileSync(new URL(`${pack}/${cue}.mp3`, directory)).toString('base64'),
});

test('the picker covers all 560 recordings; category, Chinese and identifier search agree', async () => {
  assert.equal(cues.length, 112);
  assert.equal(packs.length, 5);
  assert.deepEqual(new Set(cues.map(c => c.category)), new Set(Object.keys(categories)));
  assert.ok(searchCues(cues, 'currency', ' 神圣石 ').some(c => c.id === sample.cue));
  assert.equal(searchCues(cues, '', 'POE2LAB_DIVINE')[0].id, sample.cue);
  assert.equal(searchCues(cues, 'gem', 'poe2lab_divine').length, 0);
  const files = new Set();
  for (const pack of packs) for (const { id } of cues) {
    const clip = simulatedClip(`CustomAlertSoundOptional PoE2Lab_${pack}/${id}.mp3 150`, packs);
    assert.deepEqual(clip, { pack, cue: id, volume: 150 });
    assert.ok((await load(pack, id)).data_url.length > 256);
    files.add(`${pack}/${id}`);
  }
  assert.equal(files.size, 560);
});

test('simulator rejects external audio, arbitrary paths, invalid packs and muted alerts', () => {
  const file = `PoE2Lab_${sample.pack}/${sample.cue}.mp3`;
  assert.deepEqual(simulatedClip(`CustomAlertSound "${file}" 150`, packs), sample);
  for (const directive of [
    `CustomAlertSoundOptional ../${file} 200`, 'PlayAlertSound 1 100',
    'CustomAlertSoundOptional PoE2Lab_unknown/poe2lab_divine.mp3 100',
    `CustomAlertSoundOptional ${file} 0`, `CustomAlertSoundOptional ${file} 301`,
    'CustomAlertSound "test.mp3" 100', undefined,
  ]) assert.equal(simulatedClip(directive, packs), null);
});

function audioRecorder() {
  const clips = [];
  const states = [];
  const notify = (state, error) => states.push([state, error]);
  const make = src => {
    const element = {
      src, paused: true, volume: 1, play() { this.paused = false; }, pause() { this.paused = true; },
    };
    clips.push(element);
    return element;
  };
  return { make, states, notify, clips };
}

test('audition plays selected bytes with live volume, stops at zero and finishes cleanly', async () => {
  const { make, clips, notify, states } = audioRecorder();
  const play = createAuditionPlayer(load, make);
  const first = play(sample, notify);
  await settle();
  assert.equal(clips[0].src, (await load(sample.pack, sample.cue)).data_url);
  assert.equal(clips[0].volume, 0.5);
  assert.equal(clips[0].paused, false);
  first.setVolume(300);
  assert.equal(clips[0].volume, 1);
  first.setVolume(0);
  assert.equal(clips[0].paused, true);
  play({ ...sample, pack: packs[1] }, notify);
  await settle();
  assert.notEqual(clips[0].src, clips[1].src);
  clips[1].onended();
  assert.deepEqual(states.map(s => s[0]), ['loading', 'playing', 'idle', 'loading', 'playing', 'idle']);
});

test('switching audition invalidates previous IPC response; unmount stops pending playback', async () => {
  const { make, clips, notify } = audioRecorder();
  let resolve;
  const play = createAuditionPlayer((pack, cue) => pack === packs[0]
    ? new Promise(r => { resolve = r; }) : load(pack, cue), make);
  const stale = play(sample, notify);
  const next = play({ ...sample, pack: packs[2] }, notify);
  await settle();
  resolve(await load(packs[0], sample.cue));
  stale.stop();
  await settle();
  assert.equal(clips.length, 1);
  assert.equal(clips[0].paused, false);
  next.stop();
  assert.equal(clips[0].paused, true);
  play(sample, notify).stop();
  resolve(await load(packs[0], sample.cue));
  await settle();
  assert.equal(clips.length, 1);
});

test('missing clips, playback rejection and mismatched IPC responses are visible, not fake sounds', async () => {
  const { make, clips, notify, states } = audioRecorder();
  const wrong = async () => load(packs[2], sample.cue);
  createAuditionPlayer(wrong, make)(sample, notify);
  await settle();
  assert.equal(clips.length, 0);
  assert.equal(states.at(-1)[0], 'error');
  createAuditionPlayer(load, src => ({ ...make(src), play: async () => { throw new Error('blocked'); } }))(sample, notify);
  await settle();
  assert.match(states.at(-1)[1], /blocked/);
  createAuditionPlayer(async () => { throw new Error('missing'); }, make)(sample, notify);
  await settle();
  assert.match(states.at(-1)[1], /missing/);
});

test('per-tier pins, explicit silence and mixed voices survive saving and successive theme changes', () => {
  const theme = (icon_shape, voice_pack_id) => ({
    voice_pack_id, sound_volume: 260, icon_strategy: 'all', pinned: [],
    tiers: { high: { icon_shape, icon_color: 'Red', icon_size: 1, icon_enabled: true, sound_choice: 'auto' },
      low: { icon_shape, icon_color: 'Green', sound_choice: 'auto' } },
  });
  const start = theme('Circle', packs[0]);
  const edit = structuredClone(start);
  Object.assign(edit.tiers.high, { icon_shape: 'Star', sound_pack: packs[2], sound_choice: sample.cue });
  edit.tiers.low.sound_choice = 'none';
  edit.sound_volume = 0;
  edit.icon_strategy = 'mid_high';
  const saved = switchTheme(pinEdits(start, edit), theme('Star', packs[2]));
  const final = switchTheme(JSON.parse(JSON.stringify(saved)), theme('Diamond', 'builtin'));
  assert.deepEqual(final.tiers.high, edit.tiers.high);
  assert.equal(final.tiers.low.icon_shape, 'Diamond');
  assert.equal(final.tiers.low.sound_choice, 'none');
  assert.equal(final.voice_pack_id, packs[0]);
  assert.equal(final.sound_volume, 0);
  assert.equal(final.icon_strategy, 'mid_high');
  assert.equal(switchTheme(start, theme('Star', packs[1])).voice_pack_id, packs[1]);
});
