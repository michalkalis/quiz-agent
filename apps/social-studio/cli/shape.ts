// Turns a question row into on-screen text. Deterministic string handling
// only: the "why" line is the first sentence of the question's own
// explanation, never rewritten by a model.
import type {Language, ReelQuestion} from '../src/types';

/** Raw input: a prod row (fetch_question.py) or a hand-written JSON file. */
export type QuestionInput = {
	id: string;
	language: Language;
	category: string;
	question: string;
	/** Prod rows: correct_answer (+ headline_answer); JSON files may use `answer`. */
	answer?: string;
	correct_answer?: unknown;
	correct_answer_key?: string | null;
	headline_answer?: string | null;
	explanation?: string | null;
	/** Prod rows: {"a": "...", "b": "..."}; JSON files may pass a plain list. */
	possible_answers?: Record<string, string> | null;
	options?: string[];
	/** Existing app clip: local path or URL (JSON input), or base64 (prod fetch). */
	audio?: string | null;
	audio_b64?: string | null;
	spoken_text?: string;
	/** The app's "hear it" clip of the explanation (prod fetch), if any. */
	explanation_audio_b64?: string | null;
	/** Round reels: the answer said by the app voice. */
	answer_audio_b64?: string | null;
	/** Prod rows: what the app reads (question with its options, explanation, a reel's answer), clip or not. */
	app_texts?: {question: string; explanation?: string; answer?: string};
	/** Prod rows: the question's source, shown on the approval page. */
	source_url?: string | null;
};

/** Public text rule: no dashes as punctuation (hyphenated words stay). */
export const noDashes = (s: string) =>
	s
		.replace(/\s+[—–-]\s+/g, ', ')
		.replace(/\s*[—–]\s*/g, ', ')
		.replace(/,\s*,/g, ',')
		.trim();

/** First full sentence of the explanation, never cut: the card fits it
 * (src/fitWhy.ts shrinks the font, or falls back to a clause ending at a comma). */
export const oneSentence = (text: string | null | undefined): string => {
	if (!text) return '';
	const clean = noDashes(text.replace(/\s+/g, ' ').trim());
	// A sentence ends at . ! ? followed by a space and an uppercase letter or quote
	// (so "Dr. Who" or "3.5" do not cut it).
	const m = clean.match(/^.+?[.!?](?=\s+["'„“A-ZÁČĎÉÍĽĹŇÓÔŔŠŤÚÝŽ])/u);
	return m ? m[0] : clean;
};

const SENTENCE_END = /(?<=[.!?])\s+(?=["'„“A-ZÁČĎÉÍĽĹŇÓÔŔŠŤÚÝŽ0-9])/u;
/** Longest on-screen part of the explanation: about two lines on the reel card. */
export const PART_MAX_CHARS = 110;

/** Splits a sentence at the comma or semicolon nearest its middle until every
 * piece fits; a sentence without one stays whole. Words are never changed. */
const splitLong = (sentence: string): string[] => {
	if (sentence.length <= PART_MAX_CHARS) return [sentence];
	const cuts = [...sentence.matchAll(/[,;:](?=\s)/g)].map((m) => m.index! + 1);
	if (!cuts.length) return [sentence];
	const mid = sentence.length / 2;
	const cut = cuts.reduce((best, c) => (Math.abs(c - mid) < Math.abs(best - mid) ? c : best));
	return [...splitLong(sentence.slice(0, cut).trim()), ...splitLong(sentence.slice(cut).trim())];
};

/** The whole explanation as short on-screen parts (sentences, long ones split at a comma). */
export const explainParts = (text: string): string[] =>
	text ? text.split(SENTENCE_END).flatMap(splitLong).filter(Boolean) : [];

/** The app's labels (mcq_matcher.option_labels): read from the clip text when there is
 * one ("… A: 1918."), else its rule: letters when an option is a number, numbers otherwise. */
const optionLabels = (raw: QuestionInput, options: string[]): string[] => {
	const letters = raw.spoken_text ? /[?.!] A: /.test(raw.spoken_text) : options.some((o) => /^\s*\d/.test(o));
	return options.map((_, i) => (letters ? 'ABCD'[i] : String(i + 1)));
};

/** The options the voice reads after the stem. A round or a one-question reel
 * hides a question's options on screen, but the clip still reads them ("…
 * uhlí. Jedna: pravda. Dva: nepravda."), so the word timing must know about
 * them whether they are shown or not. */
export const spokenOptions = (raw: QuestionInput): string[] => raw.options ?? Object.values(raw.possible_answers ?? {});

/** Which part of the clip reads the question itself: the on-screen words are
 * spread over this share only, the rest is the options. Without it the
 * captions run late across the whole clip (cs Christmas round, 2026-12-05). */
export const stemShare = (raw: QuestionInput): number => {
	const options = spokenOptions(raw);
	if (!options.length) return 1;
	const spoken = raw.spoken_text ?? [raw.question, ...options].join(' ');
	return Math.min(1, raw.question.length / spoken.length);
};

export const shapeQuestion = (raw: QuestionInput): ReelQuestion => {
	const entries = raw.possible_answers ? Object.entries(raw.possible_answers).sort(([a], [b]) => a.localeCompare(b)) : [];
	const options = raw.options ?? entries.map(([, v]) => v);
	const correct = String(
		raw.answer ??
			raw.headline_answer ??
			(Array.isArray(raw.correct_answer) ? raw.correct_answer[0] : raw.correct_answer) ??
			'',
	);
	let correctIndex: number | null = null;
	if (options.length > 0) {
		const byKey = entries.findIndex(([k]) => k === (raw.correct_answer_key ?? correct));
		const byText = options.findIndex((o) => o.trim().toLowerCase() === correct.trim().toLowerCase());
		correctIndex = byKey >= 0 ? byKey : byText >= 0 ? byText : null;
		if (correctIndex === null) throw new Error(`${raw.id}: correct answer "${correct}" is not one of the options`);
	}
	return {
		id: raw.id,
		language: raw.language,
		category: raw.category,
		question: noDashes(raw.question),
		answer: noDashes(correctIndex !== null ? options[correctIndex] : correct),
		why: oneSentence(raw.explanation),
		explanation: noDashes((raw.explanation ?? '').replace(/\s+/g, ' ').trim()),
		options: options.map(noDashes),
		correctIndex,
		labels: optionLabels(raw, options),
	};
};
