// 3D scene videos: `npm run scene -- scenes/race-sk.json [--props-only]`.
// Voices the script's lines (cached), measures word times and the voice level per frame (drives the
// monkey's mouth), then renders the composition named in `scene`.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import type {Language} from '../src/types';
import type {SceneClip, SceneProps} from '../src/three/types';
import {APP_DIR, CACHE_DIR, PUBLIC_AUDIO_DIR} from './paths';
import {SFX, wav} from './sfx';
import {ownClip, usableClip} from './voice';
import {audioDurationMs, timeWords} from './whisper';

const FPS = 30;
/** The player in English scenes, same voice as in the app demo reel (founder approved 2026-11-06). */
const PLAYER_VOICE = 'cgSgspJ2msm6clMCkdW9';
type Line = {id: string; voice: 'app' | 'player'; text: string; show?: string};
type Script = {scene: string; language: Language; question: string; lines: Line[]};

async function eleven(url: string, body: object, file: string): Promise<string> {
	if (usableClip(file)) return file;
	const key = process.env.ELEVENLABS_API_KEY;
	if (!key) throw new Error('ELEVENLABS_API_KEY is not set (load the root .env)');
	const res = await fetch(`https://api.elevenlabs.io/v1/${url}`, {method: 'POST', headers: {'xi-api-key': key, 'Content-Type': 'application/json'}, body: JSON.stringify(body)});
	if (!res.ok) throw new Error(`ElevenLabs ${res.status} on ${url.split('/')[0]}: ${(await res.text()).slice(0, 300)}`);
	mkdirSync(path.dirname(file), {recursive: true});
	const raw = file.replace(/\.mp3$/, '.raw.mp3');
	writeFileSync(raw, Buffer.from(await res.arrayBuffer()));
	execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', raw, '-af', 'loudnorm=I=-16:TP=-1.5', '-ar', '44100', '-b:a', '128k', file]);
	return file;
}

const sha = (x: unknown) => createHash('sha1').update(JSON.stringify(x)).digest('hex').slice(0, 16);

/** Loudness per video frame, 0..1 of the clip's own loud level. */
function levels(file: string): number[] {
	const pcm = execFileSync('ffmpeg', ['-loglevel', 'error', '-i', file, '-ac', '1', '-ar', '12000', '-f', 's16le', '-'], {maxBuffer: 1 << 26});
	const s = new Int16Array(pcm.buffer, pcm.byteOffset, pcm.length >> 1);
	const n = 12000 / FPS;
	const rms = Array.from({length: Math.ceil(s.length / n)}, (_, i) => Math.sqrt(s.subarray(i * n, (i + 1) * n).reduce((a, v) => a + v * v, 0) / n));
	const top = [...rms].sort((a, b) => a - b)[Math.floor(rms.length * 0.92)] || 1;
	return rms.map((v) => Math.round(Math.min(1, v / top) * 100) / 100);
}

const file = process.argv[2];
const script = JSON.parse(readFileSync(file, 'utf8')) as Script;
const name = path.basename(file, '.json');
mkdirSync(PUBLIC_AUDIO_DIR, {recursive: true});

const clips: Record<string, SceneClip> = {};
for (const l of script.lines) {
	const out = path.join(PUBLIC_AUDIO_DIR, `${name}-${l.id}-${sha([l.voice, l.text])}.mp3`);
	if (!existsSync(out)) {
		if (l.voice === 'app') writeFileSync(out, (await ownClip(l.text, script.language)).bytes);
		else {
			const f = path.join(CACHE_DIR, 'voice', `player-${sha([PLAYER_VOICE, l.text])}.mp3`);
			copyFileSync(await eleven(`text-to-speech/${PLAYER_VOICE}?output_format=mp3_44100_128`, {text: l.text, model_id: 'eleven_flash_v2_5'}, f), out);
		}
	}
	const show = (l.show ?? l.text).split(/\s+/);
	const words = show.length > 2 ? (await timeWords(out, script.language, show)).words : show.map((text) => ({text, startMs: 0}));
	clips[l.id] = {src: `audio/${path.basename(out)}`, ms: audioDurationMs(out), levels: levels(out), words};
}
const sfx: Record<string, string> = {};
for (const [id, sound] of Object.entries(SFX)) {
	writeFileSync(path.join(PUBLIC_AUDIO_DIR, `sfx-${id}.wav`), wav(sound()));
	sfx[id] = `audio/sfx-${id}.wav`;
}
const props: SceneProps = {language: script.language, clips, sfx};
mkdirSync(path.join(APP_DIR, 'out'), {recursive: true});
const propsFile = path.join(APP_DIR, 'out', `${name}.props.json`);
writeFileSync(propsFile, JSON.stringify(props));
console.log(Object.entries(clips).map(([k, c]) => `${k} ${c.ms}ms`).join(' · '));
if (!process.argv.includes('--props-only'))
	execFileSync('npx', ['remotion', 'render', 'src/index.ts', script.scene, path.join(APP_DIR, 'out', `${name}.mp4`), `--props=${propsFile}`, '--gl=angle', '--log=error'], {stdio: 'inherit', cwd: APP_DIR});
