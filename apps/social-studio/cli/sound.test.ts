import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {SOUND_HOOK_MAX_MS, soundTimeline} from '../src/timing';
import {barsOf, levelsOf} from './loudness';
import {creditCaption, creditLine, type Rights} from './soundRights';

const json = (file: string) => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'));
const rights = json('../../quiz-agent/app/sounds/manifest.json') as Record<string, Rights>;

// A post is public for good: a sound without cleared rights must never reach one.
test('every sound of the reels has rights in the app manifest', () => {
	for (const q of json('../sounds/questions.json')) assert.ok(rights[q.clip], `${q.art}: ${q.clip}`);
});

test('a CC BY sound is credited with author, licence, change and links; our own needs nothing', () => {
	const r: Rights = {author: 'A. Author', source_page: 'https://example.org/s', license: 'CC BY 4.0', license_url: 'https://example.org/l', changes: 'shortened'};
	assert.equal(creditLine(r, 'sk'), 'Zvuk: A. Author, CC BY 4.0, upravené');
	assert.match(creditCaption(r, 'en')!, /example\.org\/s\nhttps:\/\/example\.org\/l/);
	assert.equal(creditLine({...r, license: 'own work'}, 'sk'), null);
	assert.equal(creditLine({...r, license: 'CC0'}, 'sk'), null);
});

// The player must hear the whole sound before the answer comes, and in a round the next question waits for the voice.
test('the answer never cuts the sound and a round never overlaps', () => {
	const one = {hookMs: 2400, clipMs: 10100, questionMs: 4000, answerMs: 6000, questionChars: 80, whyChars: 90};
	const t = soundTimeline([one, one, one]);
	for (const [i, s] of t.steps.entries()) {
		assert.ok(s.listen >= s.questionVoice + one.questionMs);
		assert.ok(s.reveal >= s.listen + one.clipMs);
		assert.ok(s.end >= s.answerVoice + one.answerMs);
		if (i) assert.equal(s.question, t.steps[i - 1].end);
	}
});

test('loudness follows the clip: silence is 0, the loudest part is 1', () => {
	const pcm = new Int16Array(400).fill(0, 0, 200).fill(8000, 200, 400);
	assert.deepEqual(barsOf(pcm, 4), [0, 0, 1, 1]);
	assert.equal(levelsOf(pcm, 100).length, 4);
});

// The caption stands under the video: a source address with the animal's name in it is a spoiler.
test('no credit link in a caption names the answer', () => {
	for (const q of json('../sounds/questions.json')) {
		const text = creditCaption(rights[q.clip], 'en', q.source_link);
		if (text) assert.ok(!text.toLowerCase().includes(q.art), `${q.art}: ${text}`);
	}
});

// The opening part is hand-picked for some sounds; outside the clip the video would open with silence.
test('a hand-picked opening is short enough to be an opening', () => {
	for (const q of json('../sounds/questions.json')) {
		if (!q.hookPart) continue;
		const [from, to] = q.hookPart;
		assert.ok(from >= 0 && to > from && to - from <= SOUND_HOOK_MAX_MS, q.art);
	}
});

// Trial 2026-12-30: most viewers left at 0:01, so the thing to guess must be heard at once, not after an intro.
test('with soundFirst the sound starts at zero and the question still waits for its end', () => {
	const one = {hookMs: 2000, clipMs: 6000, questionMs: 1500, answerMs: 6000, questionChars: 23, whyChars: 90};
	const t = soundTimeline([one], 0, true);
	assert.equal(t.hookClip, 0);
	assert.ok(t.steps[0].question >= t.hookClipEnd);
	assert.equal(t.steps[0].reveal, t.steps[0].listen + one.clipMs); // no silence before the answer
	assert.ok(soundTimeline([one], 900).hookClip > 900);
});
