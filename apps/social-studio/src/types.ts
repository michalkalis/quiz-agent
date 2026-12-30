export type Language = 'en' | 'sk' | 'cs';

export type TimedWord = {text: string; startMs: number};

/** One approved question, already shaped for the screen. */
export type ReelQuestion = {
	id: string;
	language: Language;
	category: string;
	question: string;
	answer: string;
	/** First full sentence of the question's explanation (never an LLM); fitWhy fits it on the card. */
	why: string;
	/** The whole explanation, unchanged (reels read it aloud in parts). */
	explanation: string;
	/** MCQ options in the order given; empty for an open question. */
	options: string[];
	/** Index into `options` of the right one (MCQ only). */
	correctIndex: number | null;
	/** Option labels as the app shows and reads them: 1–4, or A–D when an option is a number. */
	labels: string[];
};

/** How the reel opens: a separate hook card before the question (the v1
 * reel), a hook line on screen with the question from frame 1, the
 * question alone, or (founder 2026-10-26) the hook alone, big and centred,
 * then the question readable in full. */
export type Opening = 'intro' | 'fused' | 'plain' | 'solo';
/** How the explanation is shown: its first sentence under the answer (v1),
 * the whole explanation read part by part, big spoken-word captions, or
 * (founder 2026-10-25) one card: the answer read aloud, the whole explanation shown under it. */
export type ExplainStyle = 'line' | 'parts' | 'captions' | 'card';
export type ReelStyle = {opening: Opening; explain: ExplainStyle};

/** The explanation phase: the whole text, timed to its clip (or reading pace). */
export type ExplainTrack = {
	audio: string | null;
	words: TimedWord[];
	/** Parts of at most ~110 characters, each with the index of its first word. */
	parts: {text: string; firstWord: number}[];
	ms: number;
};

export type ReelProps = {
	style: ReelStyle;
	explain: ExplainTrack;
	/** The answer said by the app voice ('card' style), or null = shown only. */
	answer: {audio: string | null; ms: number};
	q: ReelQuestion;
	/** Path under public/ (staticFile) of the existing app clip, or null = no voice. */
	audio: string | null;
	/** On-screen question words with the moment each one appears. */
	words: TimedWord[];
	/** How long the question phase lasts (voice length, or reading time). */
	questionMs: number;
	/** When the MCQ options start to appear (the voice reaches them). */
	optionsAtMs: number;
	/** When the voice starts reading each MCQ option, then when it stops (empty for open questions). */
	optionAtMs: number[];
	hookIndex: number;
};

/** Bands of an App Store screenshot (1320×2868 px, fastlane/screenshots), in screenshot pixels: columns `left` to `right`, the `rows` bands stacked (a band with `pill` is clipped to that x range with round bottom ends), drawn at `scale`. */
export type SlideShot = {src: string; scale: number; left?: number; right?: number; rows: {from: number; to: number; pill?: [number, number]}[]};

export type CarouselSlideProps = {
	/** `feature`: a release carousel slide, one line + the real screen below it (#265, version 1.4). */
	kind: 'cover' | 'question' | 'answer' | 'feature';
	language: Language;
	part: number;
	questions: ReelQuestion[];
	/** Which question (0-based); its answer slide follows it right away (founder 2026-11-04). */
	index: number;
	/** Cover and feature text instead of the quiz copy (release carousels have no questions). */
	title?: string;
	sub?: string;
	/** Cover only: the line before the arrow. */
	swipe?: string;
	shot?: SlideShot;
};

/** One question of a round reel, timed like a one-question reel, plus its answer read aloud right after it. */
export type RoundItem = {
	q: ReelQuestion;
	audio: string | null;
	words: TimedWord[];
	questionMs: number;
	/** The answer said by the app voice (path under public/), or null = shown only. */
	answerAudio: string | null;
	answerMs: number;
};

export type RoundProps = {
	items: RoundItem[];
	hookIndex: number;
	/** `solo`: the hook line alone before the first question; otherwise fused onto it. */
	opening?: Opening;
	/** Replaces the language's opening line ("3 trivia questions…"), e.g. for a holiday round. */
	openLine?: string;
};

type VoiceClip = {src: string; ms: number};
/** One sound of a "guess the sound" reel. */
export type SoundItem = {
	question: string;
	answer: string;
	explanation: string;
	/** Names the photo of the answer (public/looks). */
	art: string;
	/** `levels`: loudness per frame, `bars`: the whole clip as wave bars, both 0 to 1. */
	clip: VoiceClip & {
		levels: number[];
		bars: number[];
		/** The part that opens the video: it must sound at once, fit the opening line and not give the answer away. */
		hook: {fromMs: number; ms: number};
		/** How many times in a row it plays while the time runs (a very short one twice). */
		plays: number;
	};
	/** No 3, 2, 1 on screen: the answer itself is such a number. */
	noCount?: boolean;
	questionVoice: VoiceClip | null;
	/** The answer and its explanation. */
	answerVoice: VoiceClip | null;
	/** Author and licence of a sound that asks for it. */
	credit: string | null;
};
export type SoundSource = 'speaker' | 'gramophone';
/** "Guess the sound" reel (cli/sound.ts): one sound, or a round of three. */
export type SoundProps = {
	language: Language;
	/** Opening line of a round; a single sound opens with the series name. */
	hook?: string;
	items: SoundItem[];
	/** What the sound comes out of until the answer. */
	source?: SoundSource;
	/** The opening line, read aloud. */
	introVoice?: VoiceClip | null;
	/** Trial: the sound opens the video at 0:00 and the opening line is only written, not read. */
	soundFirst?: boolean;
};
