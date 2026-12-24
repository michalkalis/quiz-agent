// npm run render -- <question-id | question.json> [--format five|abc] [--lang en|sk|cs] [--hook N] [--out DIR] [--make-voice]
//                    [--opening solo|fused|intro|plain] [--explain line|parts|captions] [--app-clips]
// npm run render -- --carousel <id,id,id> [--part N] [--lang en|sk|cs] [--out DIR]
// npm run render -- --round <id,id,id> [--lang en|sk|cs] [--out DIR] [--make-voice] [--opening solo|fused] [--open-line TEXT]   (easiest first)
// npm run render -- --release demo/release-1.4.json [--lang en|sk|cs] [--out DIR]   (release carousel + silent Pinned reel from the store screenshots, #265)
//
// Fetches approved rows read-only from prod (or reads a JSON file), voices what
// the app reads in the social voice (cli/voice.ts: George on Flash v2.5, faster
// than the app; founder 2026-11-18). --app-clips: the app's own prod clips as
// before (--make-voice: the app's TTS on prod makes a missing one), times
// the caption words with local whisper.cpp, and renders mp4 + cover jpg (reels)
// or jpg slides (carousel). Chrome = Remotion's own chrome-headless-shell.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, statSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import {parseArgs} from 'node:util';
import {bundle} from '@remotion/bundler';
import {renderMedia, renderStill, selectComposition} from '@remotion/renderer';
import {HOST_COVER_MS, LIBRARY} from '../src/host/poses';
import {HOOK_SOLO_MS, LEAD_MS, atVoiceRate, eyeOpenAt, reelTimeline, roundTimeline} from '../src/timing';
import type {PinnedProps} from '../src/Pinned';
import type {CarouselSlideProps, ExplainTrack, Host, Language, Opening, ReelProps, ReelQuestion, ReelStyle, RoundProps, SlideShot, TimedWord} from '../src/types';
import {APP_DIR, CACHE_DIR, PUBLIC_AUDIO_DIR, VOICE_CHARS_PER_WEEK, VOICE_LEDGER, runOnProd, voiceCharsLeft} from './paths';
import {explainParts, shapeQuestion, stemShare, type QuestionInput} from './shape';
import {voiceLevels} from './levels';
import {cutAnswerNumber} from './trim';
import {hasClip, ownClip} from './voice';
import {audioDurationMs, ensureWhisper, timeWords} from './whisper';

const {values, positionals} = parseArgs({
	allowPositionals: true,
	options: {
		format: {type: 'string'},
		lang: {type: 'string'},
		hook: {type: 'string'},
		out: {type: 'string'},
		carousel: {type: 'string'},
		round: {type: 'string'},
		part: {type: 'string', default: '1'},
		'make-voice': {type: 'boolean', default: false},
		// The app's own prod clips instead of the social voice (the old path, a fallback).
		'app-clips': {type: 'boolean', default: false},
		// Founder 2026-10-26: the hook alone first, then the question.
		opening: {type: 'string', default: 'solo'},
		// A round's own opening line instead of the default (e.g. "3 Christmas questions…").
		'open-line': {type: 'string'},
		// A round with a big mascot on screen: flat | plush | both (A/B test, founder 2026-12-22). One question is fine too.
		host: {type: 'string'},
		explain: {type: 'string', default: 'card'},
		// A release announcement script (demo/release-*.json): carousel slides + a silent Pinned reel, no questions.
		release: {type: 'string'},
	},
});
/** Cover = the opening screen (monkey, label, line; founder 2026-10-27), the profile grid's thumbnail. */
const SOLO_COVER_MS = 900;
const OUT = path.resolve(values.out ?? path.join(APP_DIR, 'out', values.release ? path.basename(values.release, '.json') : ''));
const LANG = values.lang as Language | undefined;

// A missing clip may be made through the app's own TTS path within the
// weekly character budget (cli/paths.ts, founder 2026-10-22 / 2026-10-24).
type LedgerEntry = {at: string; id: string; language: string; chars: number; what?: string};

const ledger = (): LedgerEntry[] => (existsSync(VOICE_LEDGER) ? JSON.parse(readFileSync(VOICE_LEDGER, 'utf8')) : []);

function logVoice(entry: LedgerEntry) {
	writeFileSync(VOICE_LEDGER, JSON.stringify([...ledger(), entry], null, 1));
}

/** Cached rows outlive one batch run only: approved question text can be
 * rewritten in place (#211 naturalness pass), so an old copy would render
 * wording the app no longer uses. */
const ROW_CACHE_MS = 6 * 60 * 60 * 1000;

/** Prod fetch: pipes scripts/fetch_question.py into the API machine. Read-only
 * unless `ensureAudio`, which lets the app's own TTS make a missing clip. */
/** `questionOnly`: no explanation clip (reels show it, only the carousel-era styles read it).
 * `answerNumber`: also the answer clip, said after its question number in a round (0 = no number). */
function fetchFromProd(id: string, lang?: Language, ensureAudio = false, questionOnly = false, answerNumber?: number): QuestionInput {
	const withAnswer = answerNumber !== undefined;
	const cacheFile = path.join(CACHE_DIR, 'rows', `${id}.${lang ?? 'native'}${withAnswer ? `.a${answerNumber}` : ''}.json`);
	if (existsSync(cacheFile) && Date.now() - statSync(cacheFile).mtimeMs < ROW_CACHE_MS) {
		const cached: QuestionInput = JSON.parse(readFileSync(cacheFile, 'utf8'));
		const done = cached.audio_b64 && (questionOnly || cached.explanation_audio_b64 || !cached.explanation) && (!withAnswer || cached.answer_audio_b64);
		// The social voice needs the texts the app reads (rows cached before 2026-11-18 lack them).
		const texts = cached.app_texts && (!withAnswer || cached.app_texts.answer !== undefined);
		if (APP_CLIPS ? done || !ensureAudio : texts) return cached;
	}
	if (ensureAudio && voiceCharsLeft(ledger()) <= 0)
		throw new Error(`${id}: the weekly voice budget (${VOICE_CHARS_PER_WEEK} characters) is used up`);
	const flags = `${ensureAudio ? ` --ensure-audio${questionOnly ? ' --question-only' : ''}` : ''}${withAnswer ? ` --answer=${answerNumber}` : ''}`;
	const out = runOnProd(`${id}${lang ? ` ${lang}` : ''}${flags}`);
	const marker = out.indexOf('@@JSON@@');
	if (marker < 0) throw new Error(`prod fetch for ${id} returned no data`);
	const row = JSON.parse(out.slice(marker + 8).trim());
	if (row.error) throw new Error(row.error);
	if (row.generated) {
		const g = row.generated as {chars: number; credits_left_before: number; clips: {what: string; chars: number; r2_key: string}[]};
		for (const c of g.clips) logVoice({at: new Date().toISOString(), id, language: row.language, chars: c.chars, what: c.what});
		console.log(
			`  voice made by the app TTS: ${g.clips.map((c) => `${c.what} ${c.chars}`).join(', ')} characters (ElevenLabs had ${g.credits_left_before} credits left, ${voiceCharsLeft(ledger())} characters left this week)`,
		);
		delete row.generated;
	}
	mkdirSync(path.dirname(cacheFile), {recursive: true});
	writeFileSync(cacheFile, JSON.stringify(row));
	return row;
}

const APP_CLIPS = values['app-clips'];

/** A row's clips replaced by the social voice reading the same texts (a carousel has no voice). */
async function withOwnVoice(row: QuestionInput, id: string, questionOnly: boolean, answerNumber?: number): Promise<QuestionInput> {
	const texts = row.app_texts;
	if (!texts) throw new Error(`${id}: the row has no app_texts to voice`);
	const todo: [keyof QuestionInput, string, string][] = [['audio_b64', 'question', texts.question]];
	if (!questionOnly && texts.explanation) todo.push(['explanation_audio_b64', 'explanation', texts.explanation]);
	if (answerNumber !== undefined && texts.answer) todo.push(['answer_audio_b64', 'answer', texts.answer]);
	const out: QuestionInput = {...row, spoken_text: texts.question, audio_b64: null, explanation_audio_b64: null, answer_audio_b64: null};
	for (const [field, what, text] of todo) {
		if (!hasClip(text, row.language) && voiceCharsLeft(ledger()) < text.length) throw new Error(`${id}: the weekly voice budget (${VOICE_CHARS_PER_WEEK} characters) is used up`);
		const {bytes, made} = await ownClip(text, row.language);
		if (made) logVoice({at: new Date().toISOString(), id, language: row.language, chars: made, what: `${what} (social voice)`});
		(out as Record<string, unknown>)[field] = bytes.toString('base64');
	}
	return out;
}

async function loadInput(arg: string, questionOnly = false, answerNumber?: number): Promise<QuestionInput> {
	if (arg.endsWith('.json')) return JSON.parse(readFileSync(path.resolve(arg), 'utf8'));
	if (!/^[0-9a-f-]{36}$/i.test(arg)) throw new Error(`expected a question id or a .json file, got "${arg}"`);
	if (APP_CLIPS || values.carousel) return fetchFromProd(arg, LANG, values['make-voice'] && !values.carousel, questionOnly, answerNumber);
	return withOwnVoice(fetchFromProd(arg, LANG, false, questionOnly, answerNumber), arg, questionOnly, answerNumber);
}

/** Puts clip bytes under public/audio/ and returns their staticFile path. */
function stageBytes(bytes: Buffer): string {
	mkdirSync(PUBLIC_AUDIO_DIR, {recursive: true});
	const name = `${createHash('sha1').update(bytes).digest('hex').slice(0, 16)}.mp3`;
	writeFileSync(path.join(PUBLIC_AUDIO_DIR, name), bytes);
	return `audio/${name}`;
}

/** Puts the existing question clip under public/audio/ and returns its staticFile path, or null. */
async function stageAudio(raw: QuestionInput): Promise<string | null> {
	let bytes: Buffer | null = null;
	if (raw.audio_b64) bytes = Buffer.from(raw.audio_b64, 'base64');
	else if (raw.audio && /^https?:\/\//.test(raw.audio)) {
		const res = await fetch(raw.audio);
		if (!res.ok) throw new Error(`audio ${raw.audio}: HTTP ${res.status}`);
		bytes = Buffer.from(await res.arrayBuffer());
	} else if (raw.audio) bytes = readFileSync(path.resolve(raw.audio));
	return bytes ? stageBytes(bytes) : null;
}

const WORD_MS = 320; // silent reading pace when there is no voice
/** A clip's length as it plays in the video (VOICE_RATE). */
const playedMs = (file: string) => atVoiceRate(audioDurationMs(file));
/** Word times measured on a clip, moved to the moment the faster voice says them. */
const playedWords = (words: TimedWord[]) => words.map((w) => ({...w, startMs: atVoiceRate(w.startMs)}));
const PART_PAUSE_MS = 500; // silent pace: a breath between explanation parts

/** The whole explanation in parts, timed to its app clip, or at reading pace without one. */
async function explainTrack(raw: QuestionInput, q: ReelQuestion): Promise<ExplainTrack> {
	const parts = explainParts(q.explanation);
	const split = parts.map((p) => p.split(/\s+/).filter(Boolean));
	const flat = split.flat();
	let n = 0;
	const indexed = parts.map((text, i) => {
		const firstWord = n;
		n += split[i].length;
		return {text, firstWord};
	});
	const audio = raw.explanation_audio_b64 ? stageBytes(Buffer.from(raw.explanation_audio_b64, 'base64')) : null;
	if (!audio || !flat.length) {
		let t = 0;
		const words = split.flatMap((ws) => {
			const timed = ws.map((text, i) => ({text, startMs: t + i * WORD_MS}));
			t += ws.length * WORD_MS + PART_PAUSE_MS;
			return timed;
		});
		return {audio: null, words, parts: indexed, ms: t};
	}
	const file = path.join(PUBLIC_AUDIO_DIR, path.basename(audio));
	await ensureWhisper();
	const {words} = await timeWords(file, q.language, flat);
	return {audio, words: playedWords(words), parts: indexed, ms: playedMs(file)};
}

type QuestionTrack = Pick<ReelProps, 'audio' | 'words' | 'questionMs' | 'optionsAtMs' | 'optionAtMs'>;

/** Where each MCQ option starts in the spoken text ("… Jedna: X. Dva: Y."): the
 * offset of its label, or of the option itself when it has none. */
function optionStarts(spoken: string, stemChars: number, options: string[]): number[] {
	let from = stemChars;
	return options.map((opt, i) => {
		const hit = spoken.indexOf(opt, from);
		if (hit < 0) return Math.round(stemChars + ((spoken.length - stemChars) * i) / options.length);
		const colon = spoken.lastIndexOf(':', hit);
		const labelStart = colon > from - 1 ? spoken.lastIndexOf(' ', colon) + 1 : hit;
		from = hit + opt.length;
		return labelStart;
	});
}

/** The question phase: the app clip timed word by word, or reading pace without one. */
async function questionTrack(raw: QuestionInput, q: ReelQuestion): Promise<QuestionTrack> {
	const displayWords = q.question.split(/\s+/).filter(Boolean);
	const audio = await stageAudio(raw);
	if (!audio) {
		const words: TimedWord[] = displayWords.map((text, i) => ({text, startMs: i * WORD_MS}));
		const optionsAtMs = displayWords.length * WORD_MS + 300;
		const questionMs = q.options.length ? optionsAtMs + q.options.length * 500 + 900 : Math.max(3500, optionsAtMs + 900);
		return {audio: null, words, questionMs, optionsAtMs, optionAtMs: [...q.options.keys(), q.options.length].map((i) => optionsAtMs + i * 500)};
	}
	const file = path.join(PUBLIC_AUDIO_DIR, path.basename(audio));
	await ensureWhisper();
	// Clips of questions with options also read them, shown or not: the stem is only the first part.
	const spoken = raw.spoken_text ?? [q.question, ...q.options].join(' ');
	const share = stemShare(raw);
	// Plus the end of the clip, so the last option stops being marked when the voice stops.
	const offsets = q.options.length ? [...optionStarts(spoken, raw.question.length, q.options), spoken.length] : [];
	const {words, optionsAtMs, extraMs} = await timeWords(file, q.language, displayWords, share, {text: spoken, offsets});
	return {audio, words: playedWords(words), questionMs: playedMs(file) + 400, optionsAtMs: atVoiceRate(optionsAtMs), optionAtMs: extraMs.map(atVoiceRate)};
}

/** A clip staged under public/ with its length, or none. */
function clipTrack(b64: string | null | undefined): {audio: string | null; ms: number} {
	if (!b64) return {audio: null, ms: 900};
	const audio = stageBytes(Buffer.from(b64, 'base64'));
	return {audio, ms: playedMs(path.join(PUBLIC_AUDIO_DIR, path.basename(audio)))};
}

/** A round's answer clip without its "Question two:" (`cli/trim.ts`); the whole clip if no cut point is found. */
function roundAnswerTrack(b64: string | null | undefined, id: string): {audio: string | null; ms: number} {
	const whole = clipTrack(b64);
	if (!whole.audio) return whole;
	const audio = whole.audio.replace(/\.mp3$/, '.answer.wav');
	if (cutAnswerNumber(path.join(PUBLIC_AUDIO_DIR, path.basename(whole.audio)), path.join(PUBLIC_AUDIO_DIR, path.basename(audio))) === null) {
		console.warn(`! ${id}: no pause after the question number found, the answer clip keeps it`);
		return whole;
	}
	return {audio, ms: playedMs(path.join(PUBLIC_AUDIO_DIR, path.basename(audio)))};
}

const NO_EXPLAIN: ExplainTrack = {audio: null, words: [], parts: [], ms: 0};

async function reelProps(raw: QuestionInput, q: ReelQuestion, hookIndex: number, style: ReelStyle): Promise<ReelProps> {
	const card = style.explain === 'card';
	return {q, ...(await questionTrack(raw, q)), hookIndex, style, explain: card ? NO_EXPLAIN : await explainTrack(raw, q), answer: card ? roundAnswerTrack(raw.answer_audio_b64, q.id) : clipTrack(null)};
}

const slug = (s: string) => s.slice(0, 8);

async function main() {
	mkdirSync(OUT, {recursive: true});
	// Stage everything that goes into public/ before bundling (the bundle copies it).
	const jobs: {composition: string; props: ReelProps | RoundProps | CarouselSlideProps | PinnedProps; name: string; still?: boolean; coverMs?: number}[] = [];

	if (values.release) {
		// Texts and screen windows per language; no prod call, no voice (the reel is silent like the pinned launch reel).
		type Slide = {title: string; sub?: string; window: string};
		type ReleaseCopy = {cover: {title: string; sub: string; swipe: string}; slides: Slide[]; video: {line: string; shots: string[]}};
		const file = JSON.parse(readFileSync(path.resolve(values.release), 'utf8')) as {
			name: string;
			windows: Record<string, Omit<SlideShot, 'src'> & {file: string}>;
			languages: Partial<Record<Language, ReleaseCopy>>;
		};
		for (const [language, copy] of Object.entries(file.languages) as [Language, ReleaseCopy][]) {
			if (LANG && language !== LANG) continue;
			const base = {language, part: 1, questions: [], index: 0};
			const name = `${file.name}-${language}`;
			// sk/cs typography: a one-letter preposition or conjunction never ends a line.
			const glue = (t?: string) => t?.replace(/(^|\s)([svkzouaiSVKZOUAI])\s/g, '$1$2\u00a0');
			jobs.push({composition: 'CarouselSlide', props: {...base, kind: 'cover', ...copy.cover, title: glue(copy.cover.title), sub: glue(copy.cover.sub)}, name: `${name}-0-cover`, still: true});
			copy.slides.forEach((slide, i) => {
				const {file: shotFile, ...window} = file.windows[slide.window];
				const shot: SlideShot = {src: `store/${language}/${shotFile}`, ...window};
				jobs.push({composition: 'CarouselSlide', props: {...base, kind: 'feature', title: glue(slide.title), sub: glue(slide.sub), shot}, name: `${name}-${i + 1}`, still: true});
			});
			// Cover = the opening line with the monkey (eyes open).
			let coverMs = 1200;
			while (eyeOpenAt(coverMs / 1000) < 1) coverMs -= 100;
			jobs.push({composition: 'Pinned', props: {language, line: copy.video.line, shots: copy.video.shots.map((f) => `store/${language}/${f}`)}, name: `${name}-reel`, coverMs});
		}
	} else if (values.round) {
		const ids = values.round.split(',').map((s) => s.trim());
		// Every answer is read right after its question, then its explanation (founder 2026-10-29, 2026-11-16).
		const raws = [];
		for (const [k, id] of ids.entries()) raws.push(await loadInput(id, true, k + 1));
		const qs = raws.map((r) => ({...shapeQuestion(r), options: [], correctIndex: null}));
		const items = [];
		for (const [k, q] of qs.entries()) {
			const {audio, words, questionMs} = await questionTrack(raws[k], q);
			if (!audio) console.warn(`! ${q.id}: no existing app clip, rendering without voice (--make-voice makes one)`);
			const {audio: answerAudio, ms: answerMs} = roundAnswerTrack(raws[k].answer_audio_b64, q.id);
			if (!answerAudio) console.warn(`! ${q.id}: no answer clip, the answer is only shown (--make-voice makes one)`);
			const levels = (src: string | null) => (values.host && src ? voiceLevels(path.join(PUBLIC_AUDIO_DIR, path.basename(src))) : undefined);
			items.push({q, audio, words, questionMs, answerAudio, answerMs, questionLevels: levels(audio), answerLevels: levels(answerAudio)});
		}
		if (!['fused', 'solo'].includes(values.opening)) throw new Error('--opening solo|fused');
		const props: RoundProps = {items, hookIndex: 0, opening: values.opening as Opening, openLine: values['open-line']};
		const timeline = roundTimeline(
			items.map((it) => it.questionMs),
			items.map((it) => ({answerMs: it.answerMs, whyChars: it.q.explanation.length})),
			props.opening === 'solo' ? HOOK_SOLO_MS : 0,
		);
		let coverMs = props.opening === 'solo' ? SOLO_COVER_MS : timeline.steps[0].cdStart - 200;
		while (eyeOpenAt(coverMs / 1000) < 1) coverMs -= 100;
		const name = `round-${qs[0].language}-${slug(qs[0].id)}`;
		if (values.host) {
			if (!['flat', 'plush', 'both'].includes(values.host)) throw new Error('--host flat|plush|both');
			const hosts = (values.host === 'both' ? ['flat', 'plush'] : [values.host]) as Host[];
			if (hosts.includes('plush') && !existsSync(path.join(APP_DIR, 'public', 'host', `${LIBRARY[LIBRARY.length - 1].name}.webp`))) throw new Error('run `npm run host` first');
			for (const host of hosts) jobs.push({composition: 'HostRound', props: {...props, host}, name: `${name}-${host}`, coverMs: HOST_COVER_MS});
		} else jobs.push({composition: 'Round', props, name, coverMs});
		console.log(`  ${(timeline.totalMs / 1000).toFixed(1)} s, ${items.length} questions`);
	} else if (values.carousel) {
		const ids = values.carousel.split(',').map((s) => s.trim());
		const qs = (await Promise.all(ids.map((id) => loadInput(id)))).map(shapeQuestion);
		const language = qs[0].language;
		const part = Number(values.part);
		const base = {language, part, questions: qs, index: 0};
		jobs.push({composition: 'CarouselSlide', props: {...base, kind: 'cover'}, name: `carousel-${language}-p${part}-0-cover`, still: true});
		// Each answer right after its question (founder 2026-11-04): 1 + 2n slides, Instagram allows 10.
		if (1 + 2 * qs.length > 10) throw new Error(`a carousel holds at most 4 questions, got ${qs.length}`);
		qs.forEach((_, i) => {
			jobs.push({composition: 'CarouselSlide', props: {...base, kind: 'question', index: i}, name: `carousel-${language}-p${part}-${2 * i + 1}-q`, still: true});
			jobs.push({composition: 'CarouselSlide', props: {...base, kind: 'answer', index: i}, name: `carousel-${language}-p${part}-${2 * i + 2}-a`, still: true});
		});
	} else {
		if (positionals.length !== 1) throw new Error('usage: npm run render -- <question-id | file.json> [--format five|abc]');
		const style = {opening: values.opening, explain: values.explain} as ReelStyle;
		if (!['intro', 'fused', 'plain', 'solo'].includes(style.opening) || !['line', 'parts', 'captions', 'card'].includes(style.explain))
			throw new Error('--opening solo|fused|intro|plain, --explain line|parts|captions|card');
		// card: the answer is read, then its explanation (founder 2026-11-16).
		// The clip opens with "Otázka číslo jedna:", cut off again like in a round:
		// a bare first word gets the wrong language ("Vinica" read "vinika", 2026-11-16).
		const raw = style.explain === 'card' ? await loadInput(positionals[0], true, 1) : await loadInput(positionals[0]);
		const q = shapeQuestion(raw);
		const format = values.format ?? (q.options.length ? 'abc' : 'five');
		if (format === 'abc' && !q.options.length) throw new Error('--format abc needs a question with options');
		// One fixed hook line (founder 2026-10-25); --hook 1 renders the challenger.
		const hook = values.hook ? Number(values.hook) : 0;
		const props = await reelProps(raw, format === 'five' ? {...q, options: [], correctIndex: null} : q, hook, style);
		if (!props.audio) console.warn(`! ${q.id}: no existing app clip, rendering without voice (--make-voice makes one)`);
		if (style.explain === 'card' && !props.answer.audio) console.warn(`! ${q.id}: no answer clip, the answer is only shown (--make-voice makes one)`);
		if (style.explain !== 'line' && style.explain !== 'card' && !props.explain.audio) console.warn(`! ${q.id}: no explanation clip, explanation shown at reading pace (--make-voice makes one)`);
		const lead = style.opening === 'intro' ? 0 : LEAD_MS;
		const timeline = reelTimeline(style, props.questionMs + lead, props.explain.ms, props.answer.ms, props.q.explanation.length);
		// Cover = the question fully on screen, just before the countdown,
		// nudged back if the monkey happens to blink on that frame.
		let coverMs = style.opening === 'solo' ? SOLO_COVER_MS : timeline.cdStart - 200;
		while (eyeOpenAt(coverMs / 1000) < 1) coverMs -= 100;
		jobs.push({
			composition: format === 'abc' ? 'ABC' : 'FiveSeconds',
			props,
			name: `${format}-${q.language}-${slug(q.id)}`,
			coverMs,
		});
		const v = APP_CLIPS ? 'app clip' : 'social voice';
		console.log(`  ${(timeline.totalMs / 1000).toFixed(1)} s, voice: ${props.audio ? v : 'none'}, ${style.explain === 'card' ? `answer voice: ${props.answer.audio ? v : 'none'}` : `explanation voice: ${props.explain.audio ? v : 'none'}`}`);
	}

	const serveUrl = await bundle({entryPoint: path.join(APP_DIR, 'src', 'index.ts')});
	for (const job of jobs) {
		const inputProps = job.props as unknown as Record<string, unknown>;
		const composition = await selectComposition({serveUrl, id: job.composition, inputProps});
		if (job.still) {
			const output = path.join(OUT, `${job.name}.jpg`);
			await renderStill({serveUrl, composition, inputProps, output, imageFormat: 'jpeg', jpegQuality: 92});
			console.log(`✓ ${output}`);
			continue;
		}
		const output = path.join(OUT, `${job.name}.mp4`);
		await renderMedia({serveUrl, composition, inputProps, codec: 'h264', outputLocation: output, crf: 18});
		const cover = path.join(OUT, `${job.name}.jpg`);
		await renderStill({serveUrl, composition, inputProps, output: cover, frame: Math.round(((job.coverMs ?? 0) / 1000) * composition.fps), imageFormat: 'jpeg', jpegQuality: 92});
		console.log(`✓ ${output}\n✓ ${cover}`);
	}
}

main().catch((e) => {
	console.error(e instanceof Error ? e.message : e);
	process.exit(1);
});
