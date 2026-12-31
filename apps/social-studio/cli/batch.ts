// npm run batch -- [--monday YYYY-MM-DD] [--seed] [--rerender] [--dry-run] [--fixed slots.json]
//
// Weekly batch (#210 sub-task 210.4): picks approved questions for next week's
// posts on both Instagram accounts (EN, SK/CZ), renders them with cli/render.ts,
// writes captions + hashtags, and saves batches/<week>.json. The manifests are
// the posted log: a question in any earlier manifest is never picked again.
// Week per account (founder 2026-10-24: 5 reels + 2 carousels). During the
// 3-week format test (founder 2026-10-25): Mon 5 Seconds · Thu A, B or C (one
// question each) · Wed and Sun a 3-question round · Fri a 5-question round ·
// Tue and Sat Road Trip Round (carousel).
// Only questions that passed the content review (batches/content-review.json,
// verdict "keep") are picked, strongest first.
// --seed (founder 2026-10-23): six launch posts per account on the weekend
// before that Monday, 10:00 / 14:00 / 18:00, added to the week's existing
// manifest so one approval page shows them all.
// --rerender: the week's unpublished posts keep their questions and are only
// rendered (and captioned) again, as a new version for the approval page.
// --fixed: hand-picked slots, e.g. a holiday round (#241 Christmas): a JSON list of
// {day, account, ids, openLine?, firstLine?, tags?, note?}; the picker fills the rest.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import {parseArgs} from 'node:util';
import {COPY} from '../src/copy';
import type {Language} from '../src/types';
import {caption, youtubeTitle, type PostFormat} from './captions';
import {APP_DIR, BATCH_DIR, CACHE_DIR, VOICE_LEDGER, runOnProd, voiceCharsLeft} from './paths';
import {shapeQuestion, type QuestionInput} from './shape';

const {values} = parseArgs({
	options: {
		monday: {type: 'string'},
		seed: {type: 'boolean', default: false},
		rerender: {type: 'boolean', default: false},
		'dry-run': {type: 'boolean', default: false},
		fixed: {type: 'string'},
	},
});
const SEED = values.seed;

type Candidate = {
	id: string;
	language: Language;
	category: string;
	chars: number;
	answer_chars: number;
	mcq: boolean;
	local_scope: string | null;
	topicality: string | null;
	timely?: boolean;
	rating: number | null;
	has_clip: boolean;
	options: Record<string, string> | null;
	explanation: string | null;
};
type Account = 'ig_en' | 'ig_skcz';
type Day = 'Mon' | 'Tue' | 'Wed' | 'Thu' | 'Fri' | 'Sat' | 'Sun';
/** Seed slots are the weekend before Monday; weekly slots run Mon..Sun. */
type Slot = {account: Account; day: Day; format: PostFormat; language: Language; time?: string; n?: number; before?: boolean; size?: number; opening?: 'solo' | 'plain'};

const CAROUSEL_SIZE = 4;
// Founder 2026-10-24: a reel question reads in under ~6 s of voice. The first
// question people see stays at 90; a round's later questions may run to 110
// (founder 2026-10-25).
const REEL_MAX_CHARS = 90;
const ROUND_LATER_MAX_CHARS = 110;
const MCQ_MAX_CHARS = 70;
const MCQ_MAX_OPTION = 22;
const CAROUSEL_MAX_CHARS = 120;
const CAROUSEL_MAX_ANSWER = 30;
// Fresh entertainment questions in a moderate share (founder 2026-10-25/26):
// about 30 % per account, and in reels they may be longer, up to 120 characters (founder 2026-12-31: 200 was too much to read).
const ENT_SHARE = 0.3;
const ENT_MAX_CHARS = 120;
const isEnt = (c: Candidate) => c.category === 'entertainment';
/** Reel length cap: an entertainment question (not MCQ) may run to ENT_MAX_CHARS. */
const capFor = (c: Candidate, cap: number) => (isEnt(c) && !c.mcq ? Math.max(cap, ENT_MAX_CHARS) : cap);

function nextMonday(): string {
	const d = new Date();
	d.setUTCDate(d.getUTCDate() + ((8 - d.getUTCDay()) % 7 || 7));
	return d.toISOString().slice(0, 10);
}
const MONDAY = values.monday ?? nextMonday();

function isoWeek(day: string): {id: string; n: number} {
	const d = new Date(`${day}T00:00:00Z`);
	d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
	const yearStart = Date.UTC(d.getUTCFullYear(), 0, 1);
	const n = Math.ceil(((d.getTime() - yearStart) / 86400000 + 1) / 7);
	return {id: `${d.getUTCFullYear()}-W${String(n).padStart(2, '0')}`, n};
}
const WEEK = isoWeek(MONDAY);
/** Opening test (founder 2026-12-31): half of the one-question reels start straight with the question. The day swaps
 * between the accounts and every week, so neither the weekday nor the format decides the result. */
const openingFor = (s: Slot) => ((s.day === 'Mon') === ((WEEK.n % 2 === 0) === (s.account === 'ig_en')) ? 'plain' : 'solo');
const DAYS: Day[] = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const dayOffset = (s: {day: Day; before?: boolean}) => DAYS.indexOf(s.day) - (s.before ? 7 : 0);
const dayDate = (s: {day: Day; before?: boolean}) => {
	const d = new Date(`${MONDAY}T00:00:00Z`);
	d.setUTCDate(d.getUTCDate() + dayOffset(s));
	return d.toISOString().slice(0, 10);
};

type Manifest = {week: string; monday: string; created: string; posts: {key: string; format: PostFormat; language: Language; status?: string; questions: {id: string}[]}[]};
const WEEK_FILE = path.join(BATCH_DIR, `${WEEK.id}.json`);
const earlier: Manifest[] = existsSync(BATCH_DIR)
	? readdirSync(BATCH_DIR)
			.filter((f) => /^\d{4}-W\d{2}\.json$/.test(f) && f !== `${WEEK.id}.json`)
			.map((f) => JSON.parse(readFileSync(path.join(BATCH_DIR, f), 'utf8')))
	: [];
// --seed adds to this week's manifest, so its questions are taken too. A
// re-run of a week keeps only its posts that already went out (the posted log).
const existing: Manifest | null = existsSync(WEEK_FILE) ? JSON.parse(readFileSync(WEEK_FILE, 'utf8')) : null;
const current: Manifest | null = existing && (SEED ? existing : {...existing, posts: existing.posts.filter((p) => p.status === 'published')});
const used = new Set([...earlier, ...(current ? [current] : [])].flatMap((m) => m.posts.flatMap((p) => p.questions.map((q) => q.id))));

function voiceCharsAvailable(): number {
	return voiceCharsLeft(existsSync(VOICE_LEDGER) ? JSON.parse(readFileSync(VOICE_LEDGER, 'utf8')) : []);
}

/** Characters a reel's new clips cost: the question when the app has no clip
 * yet, plus the answer and its explanation read aloud (founder 2026-11-16). */
const voiceCost = (c: Candidate) => (c.has_clip ? 0 : c.chars) + c.answer_chars + (c.explanation?.length ?? 0);
/** A round's answer clip also says the question number ("Otázka číslo jeden: "). */
const ANSWER_NUMBER_CHARS = 20;

function loadCandidates(): Candidate[] {
	const file = path.join(CACHE_DIR, `candidates-${new Date().toISOString().slice(0, 10)}.json`);
	if (existsSync(file)) return JSON.parse(readFileSync(file, 'utf8'));
	const out = runOnProd('--candidates');
	const marker = out.indexOf('@@JSON@@');
	if (marker < 0) throw new Error('prod candidates fetch returned no data');
	mkdirSync(CACHE_DIR, {recursive: true});
	writeFileSync(file, out.slice(marker + 8).trim());
	return JSON.parse(out.slice(marker + 8));
}

/** Content review before a batch (founder 2026-10-24: approved is not enough
 * for Instagram). Only "keep" is picked; "drop" and "hold" (a defect to fix
 * in the app first) never are. Unreviewed questions are not picked either. */
type Review = {verdict: 'keep' | 'drop' | 'hold'; stop_power: number; note: string};
const REVIEW: Record<string, Review> = JSON.parse(readFileSync(path.join(BATCH_DIR, 'content-review.json'), 'utf8'));

// Reviewer's stop power first (would a stranger stop scrolling), then the
// founder/rater score; a per-week jitter keeps equal rows from always winning.
function score(c: Candidate): number {
	const jitter = parseInt(createHash('sha1').update(c.id + WEEK.id).digest('hex').slice(0, 6), 16) / 0xffffff;
	// Home topics win on SK/CZ (2026-11-09 stats: YouTube SK & CZ's top five
	// Shorts were all Czech/Slovak, Karel Gott 4× the next one), so a local
	// question goes ahead of a general one of similar strength.
	const local = c.local_scope ? 0.15 : 0;
	// A question about a film, show or event people talk about this week goes
	// ahead of an evergreen one of similar strength while its window runs
	// (trend experiment, founder 2026-11-18; docs/research/social-trends-capture-2026-11-18.md).
	const timely = c.timely ? 0.2 : 0;
	return (REVIEW[c.id]?.stop_power ?? 0) / 10 + (c.rating ?? 0.7) * 0.3 + local + timely + jitter * 0.05;
}

const fitsAccount = (c: Candidate, s: Slot) =>
	c.language === s.language && (s.account === 'ig_en' ? c.local_scope === null : [null, 'sk', 'cz'].includes(c.local_scope));

function plan(): Slot[] {
	// SK/CZ: one language per post, alternating, flipped every week.
	const [a, b]: Language[] = WEEK.n % 2 ? ['sk', 'cs'] : ['cs', 'sk'];
	const week: [Day, PostFormat, Language, Language][] = [
		['Mon', 'five', 'en', a],
		['Tue', 'carousel', 'en', b],
		['Wed', 'round', 'en', a],
		['Thu', 'abc', 'en', b],
		['Fri', 'round', 'en', a],
		['Sat', 'carousel', 'en', a],
		['Sun', 'round', 'en', b],
	];
	const size = (day: Day) => (day === 'Fri' ? 5 : 3);
	return week.flatMap(([day, format, en, skcz]) => [
		{account: 'ig_en' as const, day, format, language: en, ...(format === 'round' ? {size: size(day)} : {})},
		{account: 'ig_skcz' as const, day, format, language: skcz, ...(format === 'round' ? {size: size(day)} : {})},
	]);
}

// Launch posts. EN reels only: its clips are there and its carousel part 1
// runs Tuesday. SK/CZ carousels in cs only (no cs carousel yet; the sk part 1
// runs Tuesday), so part numbers go up in posting order.
function seedPlan(): Slot[] {
	const en: PostFormat[] = ['five', 'five', 'abc', 'five', 'five', 'five'];
	const skcz: [PostFormat, Language][] = [['five', 'sk'], ['carousel', 'cs'], ['five', 'cs'], ['abc', 'sk'], ['carousel', 'cs'], ['five', 'sk']];
	return en.flatMap((format, i) => {
		const at = {day: (i < 3 ? 'Sat' : 'Sun') as Day, before: true, time: ['10:00', '14:00', '18:00'][i % 3], n: (i % 3) + 1};
		return [
			{account: 'ig_en' as const, ...at, format, language: 'en' as Language},
			{account: 'ig_skcz' as const, ...at, format: skcz[i][0], language: skcz[i][1]},
		];
	});
}

/** A hand-picked slot (--fixed): its questions, a round's own opening line, the caption's first line and extra hashtags. */
type Fixed = {day: Day; account: Account; ids: string[]; openLine?: string; firstLine?: string; tags?: string[]; note?: string};
const FIXED: Fixed[] = values.fixed ? JSON.parse(readFileSync(values.fixed, 'utf8')) : [];

type Pick = {slot: Slot; ids: string[]; makeVoice: boolean; voiceChars?: number; fixed?: Fixed};

function pick(cands: Candidate[]): Pick[] {
	const taken = new Set([...used, ...FIXED.flatMap((f) => f.ids)]);
	const byScore = cands.filter((c) => REVIEW[c.id]?.verdict === 'keep').sort((x, y) => score(y) - score(x));
	let voiceChars = voiceCharsAvailable();
	const picks: Pick[] = [];
	const reelCategories: Record<Account, Record<string, number>> = {ig_en: {}, ig_skcz: {}};
	const picked: Record<Account, {all: number; ent: number}> = {ig_en: {all: 0, ent: 0}, ig_skcz: {all: 0, ent: 0}};
	const count = (acc: Account, cs: Candidate[]) => {
		picked[acc].all += cs.length;
		picked[acc].ent += cs.filter(isEnt).length;
	};
	// Slots with the fewest existing clips first (MCQ, then cs), so they get
	// the weekly voice budget and the others use clips the app already made.
	const clips = (s: Slot) => cands.filter((c) => c.has_clip && c.mcq === (s.format === 'abc') && fitsAccount(c, s)).length;
	// Reels pick first: carousels can use the longer questions a reel cannot.
	const rank = (s: Slot) => ({abc: 0, round: 1, five: 2, carousel: 3})[s.format];
	const order = (SEED ? seedPlan() : plan()).sort((x, y) => rank(x) - rank(y) || clips(x) - clips(y));
	for (const slot of order) {
		const fixed = FIXED.find((f) => f.day === slot.day && f.account === slot.account);
		if (fixed) {
			const rows = fixed.ids.map((id) => cands.find((c) => c.id === id));
			if (rows.some((c) => !c || c.language !== slot.language)) throw new Error(`--fixed ${slot.day} ${slot.account}: every id must be an approved ${slot.language} question`);
			const cost = rows.reduce((sum, c) => sum + voiceCost(c!) + ANSWER_NUMBER_CHARS, 0);
			voiceChars -= cost;
			count(slot.account, rows as Candidate[]);
			picks.push({slot: slot.format === 'round' ? {...slot, size: fixed.ids.length} : slot, ids: fixed.ids, makeVoice: true, voiceChars: cost, fixed});
			continue;
		}
		const fresh = byScore.filter((c) => !taken.has(c.id) && fitsAccount(c, slot));
		// Under the entertainment share, entertainment goes first (still strongest first).
		const p = picked[slot.account];
		const pool = p.ent < ENT_SHARE * (p.all + 1) ? [...fresh.filter(isEnt), ...fresh.filter((c) => !isEnt(c))] : fresh;
		if (slot.format === 'carousel') {
			const ids: string[] = [];
			const perCategory: Record<string, number> = {};
			// Questions too long for a reel first, so short ones stay for the reels.
			const longFirst = [...pool.filter((c) => c.chars > REEL_MAX_CHARS), ...pool.filter((c) => c.chars <= REEL_MAX_CHARS)];
			for (const c of longFirst) {
				if (c.mcq || c.chars > CAROUSEL_MAX_CHARS || c.answer_chars > CAROUSEL_MAX_ANSWER || (perCategory[c.category] ?? 0) >= 2) continue;
				ids.push(c.id);
				perCategory[c.category] = (perCategory[c.category] ?? 0) + 1;
				if (ids.length === CAROUSEL_SIZE) break;
			}
			if (ids.length < CAROUSEL_SIZE) throw new Error(`${slot.account} ${slot.day}: only ${ids.length} carousel questions left`);
			ids.forEach((id) => taken.add(id));
			count(slot.account, pool.filter((c) => ids.includes(c.id)));
			picks.push({slot, ids, makeVoice: false});
			continue;
		}
		if (slot.format === 'round') {
			const n = slot.size ?? 3;
			// Opener: the strongest short question (it is what people see first).
			const open = (c: Candidate) => !c.mcq && (reelCategories[slot.account][c.category] ?? 0) < 2;
			const first = pool.find((c) => open(c) && c.chars <= REEL_MAX_CHARS);
			const rest: Candidate[] = [];
			const perCategory: Record<string, number> = first ? {[first.category]: 1} : {};
			// Longer questions first, so the short ones stay for openers and one-question reels.
			for (const c of [...pool.filter((c) => c.chars > REEL_MAX_CHARS), ...pool.filter((c) => c.chars <= REEL_MAX_CHARS)]) {
				if (rest.length === n - 1) break;
				if (c === first || c.mcq || c.chars > capFor(c, ROUND_LATER_MAX_CHARS) || (perCategory[c.category] ?? 0) >= 2) continue;
				rest.push(c);
				perCategory[c.category] = (perCategory[c.category] ?? 0) + 1;
			}
			// The strongest of the rest closes the round.
			const ids = first && rest.length === n - 1 ? [first, ...rest.reverse()] : [];
			// Voice: every question without a clip, plus every answer read aloud with its explanation (a clip each).
			const cost = ids.reduce((sum, c) => sum + voiceCost(c) + ANSWER_NUMBER_CHARS, 0);
			if (!ids.length || cost > voiceChars) {
				console.warn(`! ${slot.account} ${slot.day} round of ${n} ${slot.language}: ${ids.length ? 'over the weekly voice budget' : 'not enough reviewed questions'}, slot skipped`);
				continue;
			}
			voiceChars -= cost;
			ids.forEach((c) => taken.add(c.id));
			count(slot.account, ids);
			reelCategories[slot.account][first!.category] = (reelCategories[slot.account][first!.category] ?? 0) + 1;
			picks.push({slot, ids: ids.map((c) => c.id), makeVoice: true, voiceChars: cost});
			continue;
		}
		const short = (c: Candidate) =>
			c.mcq ? c.chars <= MCQ_MAX_CHARS && Object.values(c.options ?? {}).every((o) => o.length <= MCQ_MAX_OPTION) : c.chars <= capFor(c, REEL_MAX_CHARS);
		// At most two reels of one category a week per account, so the colours vary.
		const fits = (c: Candidate) => c.mcq === (slot.format === 'abc') && short(c) && (reelCategories[slot.account][c.category] ?? 0) < 2;
		// An existing clip first, so the voice budget goes where there is none.
		let c = pool.find((c) => fits(c) && voiceCost(c) <= voiceChars);
		// No reviewed MCQ left in this language (SK/CZ, W47): a one-question reel keeps the slot.
		if (!c && slot.format === 'abc') {
			const five = (c: Candidate) => !c.mcq && c.chars <= capFor(c, REEL_MAX_CHARS) && (reelCategories[slot.account][c.category] ?? 0) < 2;
			c = pool.find((c) => five(c) && voiceCost(c) <= voiceChars);
			if (c) {
				console.warn(`! ${slot.account} ${slot.day} abc ${slot.language}: no reviewed MCQ fits, a one-question reel instead`);
				slot.format = 'five';
			}
		}
		if (!c) {
			console.warn(`! ${slot.account} ${slot.day} ${slot.format} ${slot.language}: no reviewed question fits (or the weekly voice budget is used up), slot skipped`);
			continue;
		}
		const cost = voiceCost(c);
		voiceChars -= cost;
		taken.add(c.id);
		count(slot.account, [c]);
		reelCategories[slot.account][c.category] = (reelCategories[slot.account][c.category] ?? 0) + 1;
		picks.push({slot, ids: [c.id], makeVoice: true, voiceChars: cost});
	}
	return picks.sort(
		(x, y) => dayOffset(x.slot) - dayOffset(y.slot) || (x.slot.n ?? 0) - (y.slot.n ?? 0) || x.slot.account.localeCompare(y.slot.account),
	);
}

/** The row render.ts cached for this question: plain, or with its answer clip (`.a<N>`); the question fields are the same. */
const row = (id: string): QuestionInput => {
	const dir = path.join(CACHE_DIR, 'rows');
	const [file] = readdirSync(dir)
		.filter((f) => f === `${id}.native.json` || (f.startsWith(`${id}.native.a`) && f.endsWith('.json')))
		.sort((x, y) => statSync(path.join(dir, y)).mtimeMs - statSync(path.join(dir, x)).mtimeMs);
	if (!file) throw new Error(`${id}: no cached row (render.ts writes one)`);
	return JSON.parse(readFileSync(path.join(dir, file), 'utf8'));
};

function render(args: string[]): string[] {
	const out = execFileSync('npx', ['tsx', path.join(APP_DIR, 'cli', 'render.ts'), ...args], {cwd: APP_DIR, stdio: ['ignore', 'pipe', 'inherit']}).toString();
	process.stdout.write(out);
	return [...out.matchAll(/^✓ (.+)$/gm)].map((m) => path.basename(m[1]));
}

/** --rerender: the existing week's unpublished posts, same slots and questions. */
function samePicks(): Pick[] {
	if (!existing) throw new Error(`--rerender: no ${WEEK_FILE}`);
	return existing.posts
		.filter((p) => p.status !== 'published')
		.map((p) => {
			const {account, day, format, language, size, n, before, time, opening} = p as unknown as Slot;
			return {slot: {account, day, format, language, size, n, before, time, opening} as Slot, ids: p.questions.map((q) => q.id), makeVoice: true};
		});
}

function main() {
	const picks = values.rerender ? samePicks() : pick(loadCandidates());
	console.log(`${WEEK.id} (from ${MONDAY}): ${picks.length} posts, voice budget ${voiceCharsAvailable()} characters left this week`);
	if (!values.rerender) {
		const ent = new Set(loadCandidates().filter(isEnt).map((c) => c.id));
		for (const acc of ['ig_en', 'ig_skcz'] as const) {
			const ids = picks.filter((p) => p.slot.account === acc).flatMap((p) => p.ids);
			console.log(`  ${acc}: ${ids.filter((id) => ent.has(id)).length} of ${ids.length} questions are entertainment`);
		}
	}
	for (const p of picks) console.log(`  ${p.slot.day} ${p.slot.account} ${p.slot.format} ${p.slot.language}${p.voiceChars ? ` (voice ~${p.voiceChars})` : ''}: ${p.ids.join(',')}`);
	if (values['dry-run']) return;

	const outDir = path.join(APP_DIR, 'out', WEEK.id);
	const carouselParts: Partial<Record<Language, number>> = {};
	for (const m of [...earlier, ...(current ? [current] : [])]) for (const p of m.posts) if (p.format === 'carousel') carouselParts[p.language] = (carouselParts[p.language] ?? 0) + 1;
	const posts = [];
	let n = 0;
	for (const {slot, ids, makeVoice, fixed} of picks) {
		if (!values.rerender && (slot.format === 'five' || slot.format === 'abc')) slot.opening = openingFor(slot);
		let files: string[];
		let firstLine: string;
		if (slot.format === 'carousel') {
			const part = (carouselParts[slot.language] = (carouselParts[slot.language] ?? 0) + 1);
			files = render(['--carousel', ids.join(','), '--part', String(part), '--out', outDir]);
			// Founder 2026-11-18: no part number; the hook line says what it is. ("Road trip" is allowed again since 2026-12-25.)
			firstLine = COPY[slot.language].openLine(ids.length);
		} else {
			files =
				slot.format === 'round'
					? render(['--round', ids.join(','), '--out', outDir, '--make-voice', ...(fixed?.openLine ? ['--open-line', fixed.openLine] : [])])
					: render([ids[0], '--format', slot.format, '--opening', slot.opening ?? 'solo', '--out', outDir, ...(makeVoice ? ['--make-voice'] : [])]);
			// A round's caption opens with its hook line; a one-question reel's with the question.
			firstLine = slot.format === 'round' ? COPY[slot.language].roundHook(ids.length) : row(ids[0]).question;
		}
		firstLine = fixed?.firstLine ?? firstLine;
		const rows = ids.map(row);
		const questions = rows.map((r) => {
			const q = shapeQuestion(r);
			return {id: q.id, category: q.category, question: q.question, answer: q.answer, options: q.options, explanation: r.explanation ?? '', source_url: r.source_url ?? null};
		});
		const text = caption({language: slot.language, format: slot.format, firstLine, categories: questions.map((q) => q.category), nameApp: ++n % 3 === 0, tags: fixed?.tags});
		posts.push({
			key: `${slot.day.toLowerCase()}${slot.n ?? ''}-${slot.account}`,
			...slot,
			date: dayDate(slot),
			files,
			caption: text,
			// Shorts: every reel, on the account's own channel (Trubbo EN, Trubbo SK & CZ).
			// A hand-picked slot's own first line already teases its question.
			youtube:
				slot.format !== 'carousel'
					? {title: youtubeTitle(fixed?.firstLine ?? (slot.format === 'round' ? `${firstLine} ${questions[0].question}` : questions[0].question)), description: text}
					: null,
			voice: slot.format === 'carousel' ? null : slot.format === 'round' ? 'social voice: questions + answers' : 'social voice: question + answer',
			questions,
			...(fixed?.note ? {note: fixed.note} : {}),
		});
	}
	mkdirSync(BATCH_DIR, {recursive: true});
	// A re-run week is a new version: the approval page keys decisions by it.
	const version = SEED ? (existing as {version?: number} | null)?.version : existing ? ((existing as {version?: number}).version ?? 1) + 1 : undefined;
	const manifest = current
		? {...current, ...(version ? {version, created: new Date().toISOString()} : {}), posts: [...posts, ...current.posts]}
		: {week: WEEK.id, monday: MONDAY, created: new Date().toISOString(), posts};
	writeFileSync(WEEK_FILE, JSON.stringify(manifest, null, 1));
	console.log(`✓ ${WEEK_FILE}\n  media in ${outDir}`);
}

main();
