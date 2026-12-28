// "Guess the sound" reel (9:16): the sound itself opens the video, then the question, the whole sound again
// while the time runs, the answer with its drawing. The sound is the hook, so nobody has to be filmed.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {COPY} from './copy';
import {fitWhy} from './fitWhy';
import {Monkey} from './Monkey';
import {SAFE, f, ms} from './ReelParts';
import {SoundArt} from './SoundArt';
import {FONT, INK, INK2, OK, SURF, tintFor} from './theme';
import {soundTimeline} from './timing';
import type {SoundItem, SoundProps} from './types';

const LEFT = SAFE.left;
const WIDTH = 1080 - SAFE.left - (SAFE.right - 50);
/** Drawings that need their own colour whatever the background is (a green jaguar reads wrong). */
const ART_ACCENT: Record<string, string> = {jaguar: '#FF9A3D', cheetah: '#FFD23F'};
const CARD: React.CSSProperties = {background: SURF, borderRadius: 44, color: INK};

/** ľ, ď and ť run into a tall next letter at display size ("Koľko" read as "Kolko"), so they get a little room. */
const Big: React.FC<{text: string}> = ({text}) => (
	<>
		{text.split(/([ľďť])(?=[bdfhkltíľ])/u).map((part, i) => (i % 2 ? <span key={i} style={{marginRight: '0.07em'}}>{part}</span> : part))}
	</>
);

/** The clip as bars, like a voice message: what has played is solid. */
const Wave: React.FC<{bars: number[]; progress: number; color: string; height: number}> = ({bars, progress, color, height}) => (
	<div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height, width: '100%'}}>
		{bars.map((b, i) => (
			<div key={i} style={{width: 12, borderRadius: 6, height: Math.max(12, b * height), background: color, opacity: i / bars.length < progress ? 1 : 0.32}} />
		))}
	</div>
);

export const soundLengths = (it: SoundItem) => ({
	clipMs: it.clip.ms,
	questionMs: it.questionVoice?.ms ?? 0,
	answerMs: it.answerVoice?.ms ?? 0,
	questionChars: it.question.length,
	whyChars: it.explanation.length,
});

export const Sound: React.FC<SoundProps> = ({language, hook, items}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const now = ms(frame, fps);
	const copy = COPY[language];
	const t = soundTimeline(items.map(soundLengths));
	const k = Math.max(0, now >= t.end ? items.length - 1 : t.steps.findIndex((s) => now < s.end));
	const step = t.steps[k];
	const {question, answer, explanation, art, clip, credit, tint: category} = items[k];
	const tint = tintFor(category);
	const enter = (at: number, damping = 18) => spring({frame: frame - f(at, fps), fps, config: {damping, mass: 0.7}});
	const phase = now >= t.end ? 'end' : now >= step.reveal ? 'answer' : now >= step.question ? 'question' : 'hook';

	/** Loudness of the opening sound at this moment. */
	const level = now < t.hookClipEnd ? (clip.levels[Math.floor((now / 1000) * fps)] ?? 0) : 0;
	const ring = (size: number, n: number) => <circle r={size + level * 30 * n} fill="none" stroke={tint.onBg} strokeWidth={12} opacity={level * (0.75 - 0.22 * n)} />;

	// A round's two sentences get a line each; a single hook may wrap once.
	const sentences = hook.split(/(?<=[.?!])\s+/);
	const hookSize = Math.min(...sentences.map((line) => fitWhy(line, {width: WIDTH, maxLines: sentences.length > 1 ? 1 : 2, size: 136, minSize: 84, weight: 800}).size));
	const questionSize = fitWhy(question, {width: WIDTH - 112, maxLines: 5, size: 66, minSize: 50, weight: 700}).size;
	const answerSize = fitWhy(answer, {width: WIDTH - 112, maxLines: 1, size: 104, minSize: 60, weight: 800}).size;
	const why = fitWhy(explanation, {width: WIDTH - 112, maxLines: 7, size: 46, minSize: 34, weight: 500});
	const voice = (v: {src: string} | null, at: number, key: string) =>
		v ? (
			<Sequence key={key} from={f(at, fps)}>
				<Audio src={staticFile(v.src)} />
			</Sequence>
		) : null;

	return (
		<AbsoluteFill style={{backgroundColor: tint.bg, fontFamily: FONT, color: tint.onBg}}>
			<Sequence durationInFrames={f(t.hookClipEnd, fps)}>
				<Audio src={staticFile(items[0].clip.src)} volume={(fr) => interpolate(ms(fr, fps), [t.hookClipEnd - 250, t.hookClipEnd], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})} />
			</Sequence>
			{items.map((it, i) => (
				<React.Fragment key={it.clip.src}>
					<Sequence from={f(t.steps[i].listen, fps)} durationInFrames={f(it.clip.ms, fps)}>
						<Audio src={staticFile(it.clip.src)} />
					</Sequence>
					{voice(it.questionVoice, t.steps[i].questionVoice, 'q')}
					{voice(it.answerVoice, t.steps[i].answerVoice, 'a')}
				</React.Fragment>
			))}

			{items.length > 1 && (phase === 'question' || phase === 'answer') ? (
				<div style={{position: 'absolute', left: LEFT, top: SAFE.top - 50, fontSize: 46, fontWeight: 800}}>
					{k + 1}/{items.length}
				</div>
			) : null}

			{phase === 'hook' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: SAFE.top, bottom: SAFE.bottom, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 150}}>
					<div style={{fontSize: hookSize, fontWeight: 800, lineHeight: 1.06, letterSpacing: -2, textAlign: 'center', textWrap: 'balance'}}>
						{sentences.map((line) => (
							<div key={line}>
								<Big text={line} />
							</div>
						))}
					</div>
					<div style={{position: 'relative', width: 560, height: 560, display: 'flex', justifyContent: 'center', alignItems: 'center', flexShrink: 0}}>
						<svg width={860} height={860} viewBox="-430 -430 860 860" style={{position: 'absolute'}}>
							{ring(286, 1)}
							{ring(318, 2)}
							<circle r={270} fill={SURF} />
						</svg>
						<div style={{position: 'relative'}}>
							<Monkey size={410} mood="thinking" />
						</div>
					</div>
				</div>
			) : null}

			{phase === 'question' ? (
				<>
					<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: SAFE.top + 40, display: 'flex', flexDirection: 'column', gap: 64}}>
						<div style={{...CARD, padding: '52px 56px 58px', opacity: enter(step.question), transform: `translateY(${(1 - enter(step.question)) * 50}px)`}}>
							<div style={{fontSize: questionSize, fontWeight: 700, lineHeight: 1.18, letterSpacing: -0.6}}>{question}</div>
						</div>
						{now >= step.listen ? (
							<div style={{display: 'flex', flexDirection: 'column', gap: 48, alignItems: 'center', opacity: enter(step.listen)}}>
								<Wave bars={clip.bars} progress={(now - step.listen) / clip.ms} color={tint.onBg} height={210} />
								<div style={{width: '100%', height: 18, borderRadius: 9, background: tint.onBg, transformOrigin: 'left', transform: `scaleX(${Math.max(0, (step.reveal - now) / (step.reveal - step.listen))})`}} />
							</div>
						) : null}
					</div>
					<div style={{position: 'absolute', left: LEFT, width: WIDTH, bottom: SAFE.bottom - 110, display: 'flex', justifyContent: 'center'}}>
						<Monkey size={330} mood={now >= step.listen ? 'thinking' : 'idle'} />
					</div>
				</>
			) : null}

			{phase === 'answer' ? (
				<div
					style={{...CARD, position: 'absolute', left: LEFT, width: WIDTH, top: SAFE.top + 40, padding: '40px 56px 52px', boxSizing: 'border-box', opacity: Math.min(1, enter(step.reveal) * 1.4), transform: `scale(${0.94 + 0.06 * enter(step.reveal, 14)})`}}
				>
					<div style={{display: 'flex', justifyContent: 'center', transform: `scale(${0.7 + 0.3 * enter(step.reveal, 11)})`}}>
						<SoundArt name={art} accent={ART_ACCENT[art] ?? tint.bg} width={790} />
					</div>
					<div style={{fontSize: 32, fontWeight: 700, color: OK, marginTop: 26}}>{copy.answer}</div>
					<div style={{fontSize: answerSize, fontWeight: 800, lineHeight: 1.05, letterSpacing: -2, marginTop: 4}}><Big text={answer} /></div>
					<div style={{fontSize: why.size, fontWeight: 500, lineHeight: 1.3, color: INK2, marginTop: 22, opacity: enter(step.why, 20)}}>{why.text}</div>
					{credit ? <div style={{fontSize: 24, fontWeight: 500, color: INK2, marginTop: 24}}>{credit}</div> : null}
				</div>
			) : null}

			{phase === 'end' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: SAFE.top + 160, textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', opacity: enter(t.end)}}>
					<div style={{width: 340, height: 340, borderRadius: 170, background: SURF, display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
						<Monkey size={260} mood="happy" delay={f(t.end, fps)} />
					</div>
					<div style={{fontSize: 124, fontWeight: 800, letterSpacing: -2, marginTop: 40}}>Trubbo</div>
					<div style={{fontSize: 60, fontWeight: 700, lineHeight: 1.1, marginTop: 8}}>{copy.tagline}</div>
					<div style={{fontSize: 40, fontWeight: 600, marginTop: 28}}>{copy.soon}</div>
				</div>
			) : null}
		</AbsoluteFill>
	);
};
