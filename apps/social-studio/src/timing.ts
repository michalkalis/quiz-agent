// Reel timeline (ms). The question phase length comes from the voice clip,
// or from reading time when there is no clip; the explanation phase likewise.
import type {ReelStyle} from './types';

/** Every voice clip plays this much faster (founder 2026-11-18: the voice
 * could speak faster, e.g. 1.2x). Remotion renders `playbackRate` with
 * ffmpeg's atempo, which keeps the pitch. Times measured on a clip at its
 * own speed go through `atVoiceRate` before they reach a timeline. */
// Off (founder 11-18): the artificial speed-up sounds robotic; a natural faster voice is pending.
export const VOICE_RATE = 1.0;
export const atVoiceRate = (clipMs: number) => Math.round(clipMs / VOICE_RATE);

export const HOOK_MS = 1500;
/** The hook alone on screen before the question (`solo` opening). */
export const HOOK_SOLO_MS = 1700;
/** Question shown before the voice starts, so frame 1 already reads. */
export const LEAD_MS = 250;
export const COUNTDOWN_MS = 5000;
/** v1 reveal: answer + first sentence. */
export const REVEAL_MS = 4000;
/** The answer alone before the explanation starts. */
export const ANSWER_MS = 1400;
/** The last explanation words stay up this long after the voice ends. */
export const WHY_TAIL_MS = 900;
export const END_MS = 2000;

/** `card`: the answer and then its explanation are read (`answerMs`); without a clip the explanation (`whyChars`) stays up to be read. */
export const reelTimeline = (style: ReelStyle, questionMs: number, explainMs: number, answerMs = 0, whyChars = 0) => {
	const qStart = style.opening === 'intro' ? HOOK_MS : style.opening === 'solo' ? HOOK_SOLO_MS : 0;
	const cdStart = qStart + questionMs;
	const revealStart = cdStart + COUNTDOWN_MS;
	const card = style.explain === 'card';
	const spoken = card ? spokenAnswer(revealStart + ANSWER_LEAD_MS, answerMs) : null;
	const whyStart = spoken ? spoken.whyStart : card ? revealStart + ANSWER_LEAD_MS : revealStart + ANSWER_MS;
	const endStart =
		style.explain === 'line' ? revealStart + REVEAL_MS : spoken ? spoken.end : card ? whyStart + whyHoldMs(whyChars, 10000) : whyStart + explainMs + WHY_TAIL_MS;
	return {qStart, cdStart, revealStart, whyStart, endStart, totalMs: endStart + END_MS};
};

/** Monkey eyelid openness (1 = open) at `t` seconds: a ~0.2 s blink every 2.6 s. */
export const eyeOpenAt = (t: number) => {
	const phase = (((t + 0.6) % 2.6) + 2.6) % 2.6;
	if (phase >= 0.2) return 1;
	return phase < 0.07 ? 1 - (phase / 0.07) * 0.88 : phase < 0.13 ? 0.12 : 0.12 + ((phase - 0.13) / 0.07) * 0.88;
};

/** Round reel (founder 2026-10-25): 3 or 5 questions in a row, each with a
 * countdown, then its answer right away (founder 2026-10-29: no longer all at
 * the end): the answer read aloud, then its explanation (read too since
 * 2026-11-16). */
// Founder 2026-10-25: four seconds for three questions; five for five (two felt rushed).
export const roundCountdownMs = (n: number) => (n >= 5 ? 5000 : 4000);
/** Answer card on screen before the voice says the answer. */
export const ANSWER_LEAD_MS = 300;
/** Reading time for an explanation shown on screen, per character, and its bounds. */
const WHY_MS_PER_CHAR = 50;
export const whyHoldMs = (chars: number, maxMs = 5500) => Math.min(maxMs, Math.max(2800, chars * WHY_MS_PER_CHAR));

/** The answer clip reads the answer and then its explanation (founder
 * 2026-11-16), so the explanation comes up once the answer is said and stays
 * until the voice ends. Null without a clip: the explanation is then shown
 * for its reading time. */
export const spokenAnswer = (voiceStart: number, answerMs: number) =>
	answerMs > 0 ? {whyStart: voiceStart + Math.min(answerMs, ANSWER_MS), end: voiceStart + answerMs + WHY_TAIL_MS} : null;

/** `startMs`: when the first question comes up (after a `solo` hook). */
export const roundTimeline = (questionMs: number[], answers: {answerMs: number; whyChars: number}[], startMs = 0) => {
	const countdownMs = roundCountdownMs(questionMs.length);
	let start = startMs;
	const steps = [];
	const reveals = [];
	for (const [k, qMs] of questionMs.entries()) {
		const voiceStart = start + LEAD_MS;
		const cdStart = voiceStart + qMs;
		steps.push({start, voiceStart, cdStart, end: cdStart + countdownMs});
		start = cdStart + countdownMs;
		const answerStart = start + ANSWER_LEAD_MS;
		const spoken = spokenAnswer(answerStart, answers[k].answerMs);
		const whyStart = spoken ? spoken.whyStart : answerStart;
		reveals.push({start, voiceStart: answerStart, whyStart, end: spoken ? spoken.end : whyStart + whyHoldMs(answers[k].whyChars)});
		start = reveals[k].end;
	}
	return {steps, countdownMs, reveals, endStart: start, totalMs: start + END_MS};
};

/** Sound reel: a part of the first clip opens the video (`hookMs`); then for each sound the question, the whole
 * clip while the time runs, the answer. Without a voice the texts stay up for their reading time. */
/** 3, 2, 1 starts only once the sound is over, so nobody has to listen and count at the same time. */
export const SOUND_COUNT_MS = 3000;
/** Without the numbers the picture stands still, so the answer comes sooner. */
const SOUND_THINK_MS = 1600;
/** The closing screen, long enough to read the offer. */
const SOUND_END_MS = 3000;
export const SOUND_HOOK_MAX_MS = 2800;
const SOUND_HOOK_MIN_MS = 2000;
/** `clipMs`: all playings of the clip together. */
export type SoundLengths = {hookMs: number; clipMs: number; questionMs: number; answerMs: number; questionChars: number; whyChars: number; noCount?: boolean};
/** The opening line is on screen (and read) this long before the first taste of the sound. */
const SOUND_INTRO_MS = 900;
/** `soundFirst`: the sound plays from the very first frame, with nothing said before it, runs on
 * under the countdown (no silence) and the end card is short. */
export const soundTimeline = (items: SoundLengths[], introMs = 0, soundFirst = false) => {
	const hookClip = soundFirst ? 0 : introMs ? introMs + 100 : SOUND_INTRO_MS;
	const hookClipEnd = hookClip + items[0].hookMs;
	let at = Math.max(SOUND_HOOK_MIN_MS, hookClipEnd);
	const steps = items.map((o) => {
		const question = at;
		const questionVoice = question + LEAD_MS;
		const listen = questionVoice + (o.questionMs || Math.max(2500, o.questionChars * WHY_MS_PER_CHAR)) + 200;
		const reveal = listen + Math.max(5000, o.clipMs + (soundFirst ? 0 : o.noCount ? SOUND_THINK_MS : SOUND_COUNT_MS));
		const answerVoice = reveal + ANSWER_LEAD_MS;
		const spoken = spokenAnswer(answerVoice, o.answerMs);
		const why = spoken?.whyStart ?? answerVoice + 500;
		at = spoken?.end ?? why + whyHoldMs(o.whyChars, 6500);
		return {question, questionVoice, listen, reveal, answerVoice, why, end: at};
	});
	return {hookClip, hookClipEnd, steps, end: at, totalMs: at + (soundFirst ? SOUND_END_MS / 2 : SOUND_END_MS)};
};
