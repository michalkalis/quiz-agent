// Quiz carousel (4:5 stills): cover, then each question followed
// right away by its answer (founder 2026-11-04). The answer slide quietly says
// another question follows; the last one asks for the score instead.
import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import {COPY} from './copy';
import {fitWhy, lineCount} from './fitWhy';
import {Monkey} from './Monkey';
import {FONT, INK, INK2, OK, SURF, tintFor} from './theme';
import type {CarouselSlideProps, SlideShot} from './types';

const PAD = 84;
/** Store screenshot size and background (same as the Pinned reel), so the window's edges disappear into the slide. */
const SHOT = {w: 1320, h: 2868, bg: '#E9EAEE'};

/** Display text stays on one line and scales down (visual-style rule 16); wraps only below 56 px. */
const titleSize = (title: string) => {
	if (typeof document === 'undefined') return 72;
	for (let s = 72; s >= 56; s -= 2) if (lineCount(title, s, (1080 - 2 * PAD) * 0.97, 800) <= 1) return s;
	return 72;
};

/**
 * The real screen, cut out of the App Store screenshot: only the screen's inside (`left`..`right`,
 * whose background is the slide's own, so no edge shows) and only the bands in `rows`, stacked
 * without gaps (an empty stretch of a card is left out). A band with `pill` is clipped to that
 * x range with round bottom ends: the store screenshot cuts the bottom bar off mid-height.
 */
const ShotWindow: React.FC<{shot: SlideShot}> = ({shot}) => {
	const {scale: k, left = 0, right = SHOT.w} = shot;
	return (
		<div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
			{shot.rows.map((band) => {
				const height = (band.to - band.from) * k;
				const clip = band.pill ? `inset(0 ${(right - band.pill[1]) * k}px 0 ${(band.pill[0] - left) * k}px round 0 0 ${height / 2}px ${height / 2}px)` : undefined;
				return (
					<div key={band.from} style={{position: 'relative', width: (right - left) * k, height, overflow: 'hidden', clipPath: clip}}>
						<Img src={staticFile(shot.src)} style={{position: 'absolute', width: SHOT.w * k, left: -left * k, top: -band.from * k}} />
					</div>
				);
			})}
		</div>
	);
};

const Brand: React.FC<{color: string}> = ({color}) => (
	<div style={{display: 'flex', alignItems: 'center', gap: 16}}>
		<div style={{width: 68, height: 68, borderRadius: 34, background: SURF, display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
			<Monkey size={52} />
		</div>
		<div style={{fontSize: 42, fontWeight: 800, color, letterSpacing: -0.5}}>Trubbo</div>
	</div>
);

// Why text column = slide (1080) − padding − card padding.
const Why: React.FC<{sentence: string}> = ({sentence}) => {
	const why = fitWhy(sentence, {width: 1080 - 2 * PAD - 2 * 60, maxLines: 5, size: 44, minSize: 34});
	return why.text ? <div style={{fontSize: why.size, lineHeight: 1.3, color: INK2, marginTop: 24, fontWeight: 500}}>{why.text}</div> : null;
};

export const CarouselSlide: React.FC<CarouselSlideProps> = ({kind, language, questions, index, title, sub, swipe, shot}) => {
	const copy = COPY[language];
	const q = questions[index];
	const tint = kind !== 'cover' && q ? tintFor(q.category) : tintFor('geography-world');

	if (kind === 'feature') {
		return (
			<AbsoluteFill style={{backgroundColor: SHOT.bg, fontFamily: FONT, color: INK, padding: PAD, display: 'flex', flexDirection: 'column'}}>
				<Brand color={INK} />
				{/* The heading sits at the same height on every slide; the screen is centred in the space below. */}
				<div style={{display: 'flex', flexDirection: 'column', gap: 20, marginTop: 56}}>
					<div style={{fontSize: titleSize(title ?? ''), fontWeight: 800, lineHeight: 1.05, letterSpacing: -1.2}}>{title}</div>
					{sub ? <div style={{fontSize: 40, fontWeight: 600, lineHeight: 1.25, color: INK2}}>{sub}</div> : null}
				</div>
				<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', paddingTop: 40}}>{shot ? <ShotWindow shot={shot} /> : null}</div>
			</AbsoluteFill>
		);
	}

	return (
		<AbsoluteFill style={{backgroundColor: tint.bg, fontFamily: FONT, color: INK, padding: PAD, display: 'flex', flexDirection: 'column'}}>
			<div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
				<Brand color={tint.onBg} />
				{kind !== 'cover' ? (
					<div style={{fontSize: 40, fontWeight: 700, color: tint.onBg, opacity: 0.9}}>
						{index + 1}/{questions.length}
					</div>
				) : null}
			</div>

			{kind === 'cover' ? (
				<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 36}}>
					<div style={{fontSize: 112, fontWeight: 800, lineHeight: 1.02, color: tint.onBg, letterSpacing: -2}}>{title ?? copy.openLine(questions.length)}</div>
					<div style={{fontSize: 48, fontWeight: 600, lineHeight: 1.25, color: tint.onBg, opacity: 0.9}}>{sub ?? copy.roundSub}</div>
					<div style={{display: 'flex', justifyContent: 'flex-end', alignItems: 'flex-end', gap: 30, marginTop: 20}}>
						<div style={{fontSize: 40, fontWeight: 700, color: tint.onBg, marginBottom: 40}}>{swipe ?? copy.swipe} →</div>
						<Monkey size={300} mood="thinking" />
					</div>
				</div>
			) : null}

			{kind === 'question' && q ? (
				<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 40}}>
					<div style={{background: SURF, borderRadius: 44, padding: '64px 60px', boxShadow: '0 22px 44px rgba(17,18,22,.18)'}}>
						<div style={{fontSize: q.question.length > 110 ? 60 : 68, fontWeight: 700, lineHeight: 1.17, letterSpacing: -0.6}}>{q.question}</div>
					</div>
					<div style={{display: 'flex', justifyContent: 'flex-end'}}>
						<Monkey size={200} mood="thinking" />
					</div>
				</div>
			) : null}

			{kind === 'answer' && q ? (
				<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 36}}>
					<div style={{fontSize: 44, fontWeight: 700, color: tint.onBg, opacity: 0.9}}>{copy.answer}</div>
					<div style={{background: SURF, borderRadius: 44, padding: '56px 60px', boxShadow: '0 22px 44px rgba(17,18,22,.18)'}}>
						<div style={{fontSize: q.answer.length > 22 ? 64 : 80, fontWeight: 800, lineHeight: 1.08, color: OK, letterSpacing: -0.8}}>{q.answer}</div>
						<Why sentence={q.why} />
					</div>
					<div style={{display: 'flex', justifyContent: 'flex-end'}}>
						<Monkey size={170} mood="happy" />
					</div>
				</div>
			) : null}

			{/* Founder 2026-11-04 (variant A): a quiet line says another question follows; the last answer asks for the score. */}
			{kind === 'answer' && q ? (
				index === questions.length - 1 ? (
					<div style={{fontSize: 44, fontWeight: 700, color: tint.onBg, textAlign: 'center'}}>{copy.score}</div>
				) : (
					<div style={{fontSize: 38, fontWeight: 600, color: tint.onBg, opacity: 0.75, textAlign: 'right'}}>{copy.next} →</div>
				)
			) : null}
		</AbsoluteFill>
	);
};
