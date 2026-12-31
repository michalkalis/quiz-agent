// npm run sound -- [art[+art+art],…] [--lang en|sk|cs] [--silent] [--source speaker|gramophone] [--out DIR] [--sound-first] [--still MS,MS] (stills only; negative = from the end)
//   npm run sound -- penguin,hen --lang sk            two reels, one sound each
//   npm run sound -- jaguar+hen+penguin --lang en     one reel, a round of three
//   npm run sound -- --plan sounds/plan-2026-W53.json   all posts of the plan + batches/<week>.json for the approval page
//
// "Guess the sound" reels from sounds/questions.json: the clips and their rights are the app's own
// (apps/quiz-agent/app/sounds). The app voice reads the question and the answer (cli/voice.ts);
// --sound-first starts the sound at 0:00, the series name only written (trial 2026-12-30).
// --silent renders without it, so a layout can be checked where there is no ElevenLabs key.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import {parseArgs} from 'node:util';
import {bundle} from '@remotion/bundler';
import {renderMedia, renderStill, selectComposition} from '@remotion/renderer';
import type {Language, SoundItem, SoundProps, SoundSource} from '../src/types';
import {COPY} from '../src/copy';
import {SOUND_HOOK_MAX_MS} from '../src/timing';
import {barsOf, levelsOf} from './loudness';
import {APP_DIR, BATCH_DIR, PUBLIC_AUDIO_DIR, VOICE_LEDGER} from './paths';
import {caption, youtubeTitle} from './captions';
import {creditCaption, creditLine, type Rights} from './soundRights';
import {ownClip} from './voice';
import {audioDurationMs} from './whisper';

type Texts = {question: string; answer: string; explanation: string};
export type SoundQuestion = {id: string; source_url: string; clip: string; art: string; hookPart?: [number, number]; playMs?: number; noCount?: boolean; /** Only this part of the clip is used (ms); `hookPart` then counts from its start. */ cut?: [number, number]; source_link?: string} & Partial<Record<Language, Texts>>;

const {values, positionals} = parseArgs({
	allowPositionals: true,
	options: {lang: {type: 'string', default: 'en'}, silent: {type: 'boolean', default: false}, out: {type: 'string'}, still: {type: 'string'}, plan: {type: 'string'}, source: {type: 'string', default: 'speaker'}, 'sound-first': {type: 'boolean', default: false}},
});
/** Who gets which sound when: `sounds` = one art name, or three for a round. */
type Plan = {week: string; monday: string; posts: {date: string; account: string; language: Language; sounds: string[]; source?: SoundSource}[]};
const plan = values.plan ? (JSON.parse(readFileSync(values.plan, 'utf8')) as Plan) : null;
const SOUNDS = path.resolve(APP_DIR, '../quiz-agent/app/sounds');
const FPS = 30;
const WAVE_BARS = 36;
/** Opening line of a round (three or four sounds). */
const ROUND_HOOK: Record<Language, (n: number) => string> = {
	en: (n) => `Can you guess ${n}\u00a0sounds?`,
	sk: (n) => `Uhádneš ${n}\u00a0zvuky?`,
	cs: (n) => `Uhodneš ${n}\u00a0zvuky?`,
};
/** Cover = the opening screen at the loudest moment of its first two seconds, when the picture moves most. */
const coverMs = ({clip}: SoundItem) => {
	const from = Math.round((clip.hook.fromMs / 1000) * FPS);
	const start = clip.levels.slice(from, from + 2 * FPS);
	return (start.indexOf(Math.max(...start)) / FPS) * 1000;
};
const out = path.resolve(values.out ?? path.join(APP_DIR, 'out', plan?.week ?? 'sounds'));
/** A machine without Remotion's own Chrome (the cloud) names its headless shell here. */
const browserExecutable = process.env.REMOTION_BROWSER ?? null;

const all = JSON.parse(readFileSync(path.join(APP_DIR, 'sounds', 'questions.json'), 'utf8')) as SoundQuestion[];
const rights = JSON.parse(readFileSync(path.join(SOUNDS, 'manifest.json'), 'utf8')) as Record<string, Rights>;
const wanted: {language: Language; sounds: string[]; source?: SoundSource}[] = plan?.posts ?? (positionals[0]?.split(',') ?? all.map((q) => q.art)).map((spec) => ({language: values.lang as Language, sounds: spec.split('+')}));
mkdirSync(PUBLIC_AUDIO_DIR, {recursive: true});
mkdirSync(out, {recursive: true});

const REMOTION = path.join(APP_DIR, 'node_modules', '.bin', 'remotion');
/** 16-bit mono samples of a clip. */
const samples = (file: string) => {
	const raw = execFileSync(REMOTION, ['ffmpeg', '-loglevel', 'error', '-i', file, '-ac', '1', '-ar', '16000', '-f', 'wav', '-'], {maxBuffer: 64 * 1024 * 1024});
	const data = raw.indexOf('data') + 8;
	return new Int16Array(raw.buffer.slice(raw.byteOffset + data, raw.byteOffset + data + Math.floor((raw.length - data) / 2) * 2));
};

const ledger = () => (existsSync(VOICE_LEDGER) ? JSON.parse(readFileSync(VOICE_LEDGER, 'utf8')) : []);
const logVoice = (id: string, language: Language, chars: number) =>
	writeFileSync(VOICE_LEDGER, JSON.stringify([...ledger(), {at: new Date().toISOString(), id, language, chars, what: 'sound reel (social voice)'}], null, 1));

async function voice(id: string, text: string, language: Language): Promise<{src: string; ms: number} | null> {
	if (values.silent) return null;
	const {bytes, made} = await ownClip(text, language);
	if (made) logVoice(id, language, made);
	const name = `${createHash('sha1').update(bytes).digest('hex').slice(0, 16)}.mp3`;
	const file = path.join(PUBLIC_AUDIO_DIR, name);
	writeFileSync(file, bytes);
	return {src: `audio/${name}`, ms: audioDurationMs(file)};
}

async function loadItem(art: string, language: Language): Promise<SoundItem> {
	const q = all.find((x) => x.art === art);
	const texts = q?.[language];
	if (!q || !texts) throw new Error(`"${art}" has no ${language} text in sounds/questions.json`);
	if (!rights[q.clip]) throw new Error(`${q.clip} has no rights in app/sounds/manifest.json`);
	const whole = path.join(SOUNDS, 'clips', q.clip);
	const name = q.cut ? q.clip.replace(/\.mp3$/, `-${q.cut.join('-')}.mp3`) : q.clip;
	const src = path.join(PUBLIC_AUDIO_DIR, name);
	if (q.cut) execFileSync(REMOTION, ['ffmpeg', '-loglevel', 'error', '-y', '-ss', `${q.cut[0] / 1000}`, '-t', `${(q.cut[1] - q.cut[0]) / 1000}`, '-i', whole, '-b:a', '192k', src]);
	else copyFileSync(whole, src);
	const clipMs = q.playMs ?? audioDurationMs(src);
	const pcm = samples(src).slice(0, Math.round(clipMs * 16));
	const [from, to] = q.hookPart ?? [0, Math.min(clipMs, SOUND_HOOK_MAX_MS)];
	return {
		...texts,
		art,
		clip: {src: `audio/${name}`, ms: clipMs, levels: levelsOf(pcm, 16000 / FPS), bars: barsOf(pcm, WAVE_BARS), hook: {fromMs: from, ms: to - from}, plays: clipMs < 3000 ? 2 : 1},
		noCount: q.noCount,
		questionVoice: await voice(q.id, texts.question, language),
		answerVoice: await voice(q.id, `${texts.answer}. ${texts.explanation}`, language),
		credit: creditLine(rights[q.clip], language),
	};
}

const jobs: {name: string; props: SoundProps}[] = [];
for (const {language, sounds, source} of wanted) {
	const loaded: Awaited<ReturnType<typeof loadItem>>[] = [];
	for (const art of sounds) loaded.push(await loadItem(art, language));
	const hook = loaded.length > 1 ? ROUND_HOOK[language](loaded.length) : undefined;
	jobs.push({
		name: `sound-${sounds.join('-')}-${language}${values['sound-first'] ? '-sound-first' : ''}`,
		props: {language, hook, items: loaded, source: source ?? (values.source as SoundSource), soundFirst: values['sound-first'], introVoice: values['sound-first'] ? null : await voice('intro', hook ?? COPY[language].sound.title, language)},
	});
}

const TAG: Record<Language, string> = {en: '#guessthesound', sk: '#uhádnizvuk', cs: '#uhodnizvuk'};
if (plan && !values.still) {
	const named: Record<string, number> = {};
	const posts = plan.posts.map((p, i) => {
		const {name, props} = jobs[i];
		const round = props.items.length > 1;
		const questions = p.sounds.map((art) => all.find((q) => q.art === art)!);
		// The app is named in every third post of an account, from its first one.
		const n = (named[p.account] = (named[p.account] ?? -1) + 1);
		const text = caption({language: p.language, format: round ? 'round' : 'sound', firstLine: props.hook ?? props.items[0].question, categories: ['general'], nameApp: n % 3 === 0, tags: [TAG[p.language]]});
		const credits = questions.map((q) => creditCaption(rights[q.clip], p.language, q.source_link)).filter(Boolean);
		const full = [text, ...credits].join('\n\n');
		return {
			key: `${p.date.slice(5)}-${p.account}`,
			account: p.account,
			day: new Date(`${p.date}T12:00:00Z`).toLocaleDateString('en-US', {weekday: 'short', timeZone: 'UTC'}),
			format: round ? 'round' : 'sound',
			language: p.language,
			size: props.items.length,
			date: p.date,
			files: [`${name}.mp4`, `${name}.jpg`],
			caption: full,
			youtube: {title: youtubeTitle(props.hook ?? props.items[0].question), description: full},
			voice: values.silent ? 'none' : 'social voice: questions + answers',
			questions: questions.map((q, k) => ({id: q.id, category: 'general', question: props.items[k].question, answer: props.items[k].answer, options: [], explanation: props.items[k].explanation, source_url: q.source_url})),
			note: `zvuková otázka, úvod ${p.source === 'gramophone' ? 'gramofón' : 'reproduktor'}`,
		};
	});
	const file = path.join(BATCH_DIR, `${plan.week}.json`);
	writeFileSync(file, JSON.stringify({week: plan.week, monday: plan.monday, created: new Date().toISOString(), posts}, null, 1) + '\n');
	console.log(`✓ ${file}`);
}

/** Negative = counted from the end. */
const frameAt = (atMs: number, frames: number) => Math.min(frames - 1, Math.max(0, Math.round((atMs / 1000) * FPS) + (atMs < 0 ? frames : 0)));

const serveUrl = await bundle({entryPoint: path.join(APP_DIR, 'src', 'index.ts')});
for (const {name, props} of jobs) {
	const composition = await selectComposition({serveUrl, id: 'Sound', inputProps: props, browserExecutable});
	const still = async (atMs: number, file: string) =>
		renderStill({serveUrl, composition, inputProps: props, frame: frameAt(atMs, composition.durationInFrames), output: path.join(out, file), imageFormat: 'jpeg', jpegQuality: 90, browserExecutable});
	if (values.still) {
		for (const at of values.still.split(',').map(Number)) await still(at, `${name}-${at}.jpg`);
		continue;
	}
	await renderMedia({serveUrl, composition, inputProps: props, codec: 'h264', crf: 18, outputLocation: path.join(out, `${name}.mp4`), browserExecutable});
	await still(coverMs(props.items[0]), `${name}.jpg`);
	console.log(`✓ ${name}.mp4 (${(composition.durationInFrames / FPS).toFixed(1)} s)`);
}
