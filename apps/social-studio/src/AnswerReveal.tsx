// The answer card (founder 2026-10-25): the answer big, then the whole
// explanation under it, as the app voice reads both (founder 2026-11-16).
// No repeat of the question or its number: the card comes right after it
// (founder 2026-10-30). Rounds show the whole explanation too, never only its
// first sentence: the screen says what the voice says (founder 2026-11-18).
import React from 'react';
import {COPY} from './copy';
import {fitSize} from './fitWhy';
import {typeset} from './text';
import {INK2, OK, SURF} from './theme';
import type {Language, ReelQuestion} from './types';

/** The one answer card, in reels and carousels: a quiet label, the answer in green, why. */
export const AnswerCard: React.FC<{language: Language; answer: string; why: string; width: number; whyIn?: number}> = ({language, answer, why, width, whyIn = 1}) => {
	const inner = width - 112;
	const text = typeset(why);
	const word = typeset(answer);
	const size = fitSize(word, {width: inner, maxHeight: 210, size: 120, minSize: 60, weight: 800, lineHeight: 1.05});
	const whySize = fitSize(text, {width: inner, maxHeight: 540, size: 54, minSize: 34, weight: 500, lineHeight: 1.3});
	return (
		<div style={{background: SURF, borderRadius: 44, padding: '48px 56px 56px'}}>
			<div style={{fontSize: 44, fontWeight: 600, color: INK2}}>{COPY[language].answer}</div>
			<div style={{fontSize: size, fontWeight: 800, lineHeight: 1.05, marginTop: 8, letterSpacing: -1, color: OK}}>{word}</div>
			{/* The card grows with the explanation, so it never stands there half empty. */}
			{text ? (
				<div style={{display: 'grid', gridTemplateRows: `${Math.min(1, whyIn)}fr`, overflow: 'hidden'}}>
					<div style={{minHeight: 0, fontSize: whySize, lineHeight: 1.3, textWrap: 'pretty', color: INK2, fontWeight: 500, paddingTop: 28, boxSizing: 'border-box', opacity: whyIn}}>{text}</div>
				</div>
			) : null}
		</div>
	);
};

export const AnswerReveal: React.FC<{
	q: ReelQuestion;
	appear: number;
	/** 0 → 1 as the explanation comes in, after the answer is said. */
	why: number;
}> = ({q, appear, why}) => (
	<div style={{opacity: appear, transform: `scale(${0.94 + 0.06 * appear})`}}>
		<AnswerCard language={q.language} answer={q.answer} why={q.explanation} width={920} whyIn={why} />
	</div>
);
