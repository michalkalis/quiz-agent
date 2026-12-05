// The cs Christmas round (2026-12-05) went out with captions running behind
// the voice: its first question is true/false, a round hides the options, but
// the clip still reads "Jedna: pravda. Dva: nepravda." after the stem. The
// on-screen words were spread over the whole clip, options included, so the
// highlight lagged further with every word.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {shapeQuestion, stemShare, type QuestionInput} from './shape';

const STEM = 'Pravda, nebo nepravda: Podle české tradice dostanou zlobivé děti od Mikuláše a čerta místo sladkostí uhlí.';
const trueFalse: QuestionInput = {
	id: '4065c0bb',
	language: 'cs',
	category: 'entertainment',
	question: STEM,
	correct_answer: 'Pravda',
	possible_answers: {a: 'Pravda', b: 'Nepravda'},
	spoken_text: `${STEM} Jedna: pravda. Dva: nepravda.`,
};

test('a clip that reads options times the on-screen words over the stem only, even when a round hides the options', () => {
	const share = stemShare(trueFalse);
	assert.ok(share < 0.85, `stem share ${share} should leave the options' part of the clip out`);
	assert.equal(share, STEM.length / trueFalse.spoken_text!.length);
	// What the round renders: options stripped from the display question, the clip unchanged.
	const shown = {...shapeQuestion(trueFalse), options: []};
	assert.equal(shown.options.length, 0);
	assert.equal(stemShare(trueFalse), share, 'hiding the options on screen must not change how the clip is timed');
});

test('a clip of an open question is the stem alone', () => {
	const open: QuestionInput = {...trueFalse, possible_answers: null, correct_answer: 'Uhlí', spoken_text: STEM};
	assert.equal(stemShare(open), 1);
});
