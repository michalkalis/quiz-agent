// A round (1, 3 or 5 open questions) with a big host on screen from the first frame: the question sits
// on a card above the mascot, who reads it, thinks through the countdown and cheers at the answer.
// Same timeline as Round.tsx. Made for the A/B test of the plush mascot (founder 2026-12-22): both
// versions are identical except for `host`.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {AnswerReveal} from '../AnswerReveal';
import {COPY} from '../copy';
import {fitWhy} from '../fitWhy';
import {QuestionCard, SAFE, f, ms} from '../ReelParts';
import {FONT, INK, SURF, tintFor} from '../theme';
import {HOOK_SOLO_MS, VOICE_RATE, roundTimeline} from '../timing';
import type {RoundProps} from '../types';
import {HostFigure, type Cue} from './Host';

const WIDTH = 1080 - SAFE.left - (SAFE.right - 50);
/** The mascot stands a little left of the middle, clear of the like and share buttons. */
const HOST_LEFT = 520;
const HOST_BOTTOM = 265;
const CHEER_MS = 1500;

const Timer: React.FC<{sinceMs: number; totalMs: number}> = ({sinceMs, totalMs}) => {
	const R = 74;
	const C = 2 * Math.PI * R;
	const left = Math.max(1, Math.ceil((totalMs - sinceMs) / 1000));
	return (
		<svg width={190} height={190} viewBox="-95 -95 190 190">
			<circle r={92} fill={SURF} />
			<circle r={R} fill="none" stroke={INK} strokeOpacity={0.12} strokeWidth={13} />
			<circle r={R} fill="none" stroke={INK} strokeWidth={13} strokeLinecap="round" strokeDasharray={C} strokeDashoffset={C * Math.min(1, sinceMs / totalMs)} transform="rotate(-90)" />
			<text textAnchor="middle" dominantBaseline="central" fontFamily={FONT} fontWeight={800} fontSize={86} fill={INK}>
				{left}
			</text>
		</svg>
	);
};

export const HostRound: React.FC<RoundProps> = ({items, openLine, host = 'flat'}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const now = ms(frame, fps);
	const t = roundTimeline(
		items.map((it) => it.questionMs),
		items.map((it) => ({answerMs: it.answerMs, whyChars: it.q.explanation.length})),
		HOOK_SOLO_MS,
	);
	const enter = (atMs: number, damping = 18) => spring({frame: frame - f(atMs, fps), fps, config: {damping, mass: 0.7}});
	const k = Math.max(0, now >= t.endStart ? items.length - 1 : t.reveals.findIndex((r) => now < r.end));
	const item = items[k];
	const tint = tintFor(item.q.category);
	const copy = COPY[item.q.language];

	const cues: Cue[] = [{at: 0, act: 'joy'}];
	items.forEach((_, i) => {
		cues.push({at: t.steps[i].start - (i === 0 ? 300 : 0), act: 'talk'}, {at: t.steps[i].cdStart, act: 'think'}, {at: t.reveals[i].start, act: 'joy'}, {at: t.reveals[i].start + CHEER_MS, act: 'talk'});
	});
	cues.push({at: t.endStart, act: 'joy'});
	const levelIn = (levels: number[] | undefined, startMs: number) => levels?.[Math.floor(((now - startMs) / 1000) * fps * VOICE_RATE)] ?? 0;
	const level = Math.max(levelIn(item.questionLevels, t.steps[k].voiceStart), levelIn(item.answerLevels, t.reveals[k].voiceStart));

	const clip = (src: string | null, from: number, to: number, key: string) =>
		src ? (
			<Sequence key={key} from={f(from, fps)} durationInFrames={Math.max(1, f(to - from, fps))}>
				<Audio src={staticFile(src)} playbackRate={VOICE_RATE} />
			</Sequence>
		) : null;

	const step = t.steps[k];
	const reveal = t.reveals[k];
	const phase = now >= t.endStart ? 'end' : now < t.steps[0].start ? 'open' : now >= step.end ? 'answer' : 'question';
	const sentences = (openLine ?? copy.openLine(items.length === 1 ? null : items.length)).split(/(?<=[.?!])\s+/);
	const openSize = Math.min(...sentences.map((s) => fitWhy(s, {width: WIDTH, maxLines: 1, size: 124, minSize: 88, weight: 800}).size));

	return (
		<AbsoluteFill style={{backgroundColor: tint.bg, fontFamily: FONT, color: INK}}>
			{items.map((it, i) => clip(it.audio, t.steps[i].voiceStart, t.steps[i].cdStart, `q${i}`))}
			{items.map((it, i) => clip(it.answerAudio, t.reveals[i].voiceStart, t.reveals[i].end, `a${i}`))}
			<HostFigure kind={host} cues={cues} level={level} left={HOST_LEFT} bottom={HOST_BOTTOM} />
			{phase === 'open' ? (
				<div style={{position: 'absolute', left: SAFE.left, right: SAFE.right - 50, top: SAFE.top + 60, color: tint.onBg, fontSize: openSize, fontWeight: 800, lineHeight: 1.06, letterSpacing: -2.5, textAlign: 'center'}}>
					{sentences.map((s) => (
						<div key={s} style={{textWrap: 'balance'}}>
							{s}
						</div>
					))}
				</div>
			) : null}
			{phase === 'question' || phase === 'answer' ? (
				<>
					{items.length > 1 ? (
						<div style={{position: 'absolute', top: SAFE.top - 40, left: SAFE.left, display: 'flex', gap: 10, alignItems: 'center'}}>
							{items.map((_, i) => (
								<div key={i} style={{width: i === k ? 46 : 18, height: 18, borderRadius: 9, background: tint.onBg, opacity: i <= k ? 1 : 0.35}} />
							))}
							<div style={{fontSize: 40, fontWeight: 800, color: tint.onBg, marginLeft: 6}}>
								{k + 1}/{items.length}
							</div>
						</div>
					) : null}
					<div style={{position: 'absolute', top: SAFE.top + 30, left: SAFE.left, right: SAFE.right - 50}}>
						{phase === 'question' ? (
							<QuestionCard
								q={item.q}
								words={item.words}
								tMs={now - step.voiceStart}
								optionsAtMs={step.cdStart - step.voiceStart}
								revealed={false}
								appear={enter(step.start)}
								readable
								markBg={tint.bg}
								markInk={tint.onBg}
							/>
						) : (
							<AnswerReveal key={k} q={item.q} appear={enter(reveal.start, 16)} why={enter(reveal.whyStart, 20)} startFrame={f(reveal.start, fps)} hosted />
						)}
					</div>
					{phase === 'question' && now >= step.cdStart ? (
						<div style={{position: 'absolute', left: SAFE.left, top: 960, transform: `scale(${enter(step.cdStart, 14)})`}}>
							<Timer sinceMs={now - step.cdStart} totalMs={t.countdownMs} />
						</div>
					) : null}
				</>
			) : null}
			{phase === 'end' ? (
				<div style={{position: 'absolute', left: SAFE.left, right: SAFE.right - 50, top: SAFE.top + 40, color: tint.onBg, textAlign: 'center', opacity: enter(t.endStart)}}>
					<div style={{fontSize: 130, fontWeight: 800, letterSpacing: -2, lineHeight: 1}}>Trubbo</div>
					<div style={{fontSize: 60, fontWeight: 700, lineHeight: 1.1, marginTop: 26}}>{copy.tagline}</div>
					<div style={{fontSize: 40, fontWeight: 600, opacity: 0.85, marginTop: 22}}>{copy.soon}</div>
				</div>
			) : null}
		</AbsoluteFill>
	);
};
