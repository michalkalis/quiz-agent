// Quiz carousel (4:5 stills): cover, then each question followed
// right away by its answer (founder 2026-11-04). One line at the bottom says what the next slide is.
import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import {COPY} from './copy';
import {AnswerCard} from './AnswerReveal';
import {fitSize, lineCount} from './fitWhy';
import {Monkey} from './Monkey';
import {typeset} from './text';
import {FONT, INK, INK2, SURF, tintFor} from './theme';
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

/** `icon` off on the cover: the big mascot is already there. */
const Brand: React.FC<{color: string; icon?: boolean}> = ({color, icon = true}) => (
	<div style={{display: 'flex', alignItems: 'center', gap: 16, height: 68}}>
		{icon ? (
			<div style={{width: 68, height: 68, borderRadius: 34, background: SURF, display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
				<Monkey size={52} />
			</div>
		) : null}
		<div style={{fontSize: 42, fontWeight: 800, color, letterSpacing: -0.5}}>Trubbo</div>
	</div>
);

export const CarouselSlide: React.FC<CarouselSlideProps> = ({kind, language, questions, index, title, sub, swipe, shot}) => {
	const copy = COPY[language];
	const q = questions[index];
	const question = typeset(q?.question ?? '');
	const tint = kind !== 'cover' && q ? tintFor(q.category) : tintFor('geography-world');

	if (kind === 'feature') {
		return (
			<AbsoluteFill style={{backgroundColor: SHOT.bg, fontFamily: FONT, color: INK, padding: PAD, display: 'flex', flexDirection: 'column'}}>
				<Brand color={INK} />
				{/* The heading sits at the same height on every slide; the screen is centred in the space below. */}
				<div style={{display: 'flex', flexDirection: 'column', gap: 20, marginTop: 56}}>
					<div style={{fontSize: titleSize(title ?? ''), fontWeight: 800, lineHeight: 1.05, letterSpacing: -1.2}}>{typeset(title ?? '')}</div>
					{sub ? <div style={{fontSize: 40, fontWeight: 600, lineHeight: 1.25, color: INK2}}>{typeset(sub)}</div> : null}
				</div>
				<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', paddingTop: 40}}>{shot ? <ShotWindow shot={shot} /> : null}</div>
			</AbsoluteFill>
		);
	}

	return (
		<AbsoluteFill style={{backgroundColor: tint.bg, fontFamily: FONT, color: INK, padding: PAD, display: 'flex', flexDirection: 'column'}}>
			<div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
				<Brand color={tint.onBg} icon={kind !== 'cover'} />
				{kind !== 'cover' ? (
					<div style={{fontSize: 40, fontWeight: 700, color: tint.onBg}}>
						{index + 1}/{questions.length}
					</div>
				) : null}
			</div>

			{kind === 'cover' ? (
				<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 36}}>
					<div style={{fontSize: 112, fontWeight: 800, lineHeight: 1.02, color: tint.onBg, letterSpacing: -2}}>{typeset(title ?? copy.openLine(questions.length))}</div>
					{sub ? <div style={{fontSize: 48, fontWeight: 600, lineHeight: 1.25, color: tint.onBg}}>{typeset(sub)}</div> : null}
					<div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 20}}>
						<div style={{fontSize: 52, fontWeight: 700, color: tint.onBg}}>{swipe ?? copy.swipe} →</div>
						<Monkey size={300} mood="thinking" />
					</div>
				</div>
			) : null}

			{kind !== 'cover' && q ? (
				<>
					<div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
						{kind === 'question' ? (
							<div style={{background: SURF, borderRadius: 44, padding: '64px 60px'}}>
								<div style={{fontSize: fitSize(question, {width: 1080 - 2 * PAD - 120, maxHeight: 700, size: 96, minSize: 56, weight: 700, lineHeight: 1.17}), fontWeight: 700, lineHeight: 1.17, letterSpacing: -0.6, textWrap: 'pretty'}}>{question}</div>
							</div>
						) : (
							<AnswerCard language={language} answer={q.answer} why={q.why} width={1080 - 2 * PAD} />
						)}
					</div>
					{/* What the next swipe brings; the last answer asks for the score instead (founder 2026-11-04). */}
					<div style={{fontSize: 48, fontWeight: 700, color: tint.onBg}}>{kind === 'question' ? `${copy.answer} →` : index < questions.length - 1 ? `${copy.next} →` : copy.score}</div>
				</>
			) : null}
		</AbsoluteFill>
	);
};
