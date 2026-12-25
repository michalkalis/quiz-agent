// One question, grown-up: the question is on screen and read from the first frame, a thin line counts the
// time, the answer replaces the question. The mascot is a dry host in a real-looking room (`podcast`, `bar`)
// or looks over an edge under big type (`text`). Pictures come from cli/look.ts.
import React from 'react';
import {AbsoluteFill, Audio, Img, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {COPY} from '../copy';
import {fitWhy} from '../fitWhy';
import {SAFE, f, ms} from '../ReelParts';
import {FONT, INK} from '../theme';
import {Monkey} from '../Monkey';
import type {Host, RoundItem} from '../types';
import {EDGE_Y, FRAMING, LOOK_FPS, timelineOf, type LookName} from './acting';

const FLAT_TOP: Record<LookName, number> = {podcast: 950, bar: 905, text: 830};
const PAPER = '#F1F1EE';
const LEFT = SAFE.left;
const WIDTH = 1080 - 2 * LEFT;
const TOP = SAFE.top;

export const LookRound: React.FC<{look: LookName; item: RoundItem; host?: Host}> = ({look, item, host = 'plush'}) => {
	const frame = useCurrentFrame();
	const {fps, durationInFrames} = useVideoConfig();
	const now = ms(frame, fps);
	const t = timelineOf(item);
	const step = t.steps[0];
	const reveal = t.reveals[0];
	const cam = FRAMING[look];
	const copy = COPY[item.q.language];
	const color = look === 'text' ? INK : '#FFFFFF';
	const phase = now >= t.endStart ? 'end' : now >= reveal.start ? 'answer' : 'question';
	const fade = (at: number, len = 220) => interpolate(now, [at, at + len], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
	const dir = `looks/${look}`;
	const pic = String(Math.floor((now / 1000) * LOOK_FPS)).padStart(3, '0');
	/** Today's drawing in the same place, for the other side of the A/B test. */
	const flat = (
		<div style={{position: 'absolute', left: 540 - 300, top: FLAT_TOP[look], filter: look === 'text' ? undefined : 'brightness(.82) saturate(.9)'}}>
			<Monkey size={600} mood={phase === 'question' && now >= step.cdStart ? 'thinking' : 'idle'} />
		</div>
	);
	const mascot = host === 'flat' ? flat : <Img src={staticFile(`${dir}/m-${pic}.png`)} style={{position: 'absolute', left: cam.x, top: cam.y + (cam.drop ?? 0), width: cam.w, height: cam.h}} />;
	const qSize = fitWhy(item.q.question, {width: WIDTH, maxLines: look === 'text' ? 5 : 4, size: look === 'text' ? 98 : 88, minSize: 60, weight: 800}).size;
	const why = fitWhy(item.q.explanation, {width: WIDTH, maxLines: 5, size: 46, minSize: 36, weight: 500});
	const answerSize = fitWhy(item.q.answer, {width: WIDTH, maxLines: 1, size: 156, minSize: 84, weight: 800}).size;
	const push = interpolate(frame, [0, durationInFrames], [1, 1.05]);

	return (
		<AbsoluteFill style={{backgroundColor: look === 'text' ? PAPER : '#0E0B0A', fontFamily: FONT, color}}>
			{item.audio ? (
				<Sequence from={f(step.voiceStart, fps)} durationInFrames={f(step.cdStart - step.voiceStart, fps)}>
					<Audio src={staticFile(item.audio)} />
				</Sequence>
			) : null}
			{item.answerAudio ? (
				<Sequence from={f(reveal.voiceStart, fps)} durationInFrames={f(reveal.end - reveal.voiceStart, fps)}>
					<Audio src={staticFile(item.answerAudio)} />
				</Sequence>
			) : null}
			{look === 'text' ? (
				<>
					<div style={{position: 'absolute', inset: 0, height: EDGE_Y, overflow: 'hidden'}}>{mascot}</div>
					<div style={{position: 'absolute', left: 0, right: 0, top: EDGE_Y, bottom: 0, background: INK}} />
					{/* The hands lie over the edge. */}
					{(host === 'flat' ? [] : [-1, 1]).map((side) => (
						<div key={side} style={{position: 'absolute', inset: 0, clipPath: `ellipse(88px 92px at ${540 + side * 418}px ${EDGE_Y + 8}px)`}}>
							{mascot}
						</div>
					))}
				</>
			) : (
				<AbsoluteFill style={{transform: `scale(${push})`, transformOrigin: '50% 62%'}}>
					<Img src={staticFile(`${dir}/back.png`)} style={{position: 'absolute', inset: 0}} />
					{mascot}
					<Img src={staticFile(`${dir}/front.png`)} style={{position: 'absolute', inset: 0}} />
				</AbsoluteFill>
			)}
			{look === 'text' ? null : <div style={{position: 'absolute', inset: 0, height: 1000, background: 'linear-gradient(rgba(10,7,6,.72) 0%, rgba(10,7,6,.62) 60%, rgba(10,7,6,0) 100%)'}} />}
			{phase === 'question' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: TOP}}>
					<div style={{fontSize: qSize, fontWeight: 800, lineHeight: 1.08, letterSpacing: -qSize * 0.022}}>
						{item.words.map((w, i) => (
							<React.Fragment key={i}>
								<span style={{opacity: 0.6 + 0.4 * fade(step.voiceStart + w.startMs - 60, 120)}}>{w.text}</span>{' '}
							</React.Fragment>
						))}
					</div>
					<div style={{position: 'absolute', top: -44, left: 0, right: 0, height: 8, borderRadius: 4, background: color, transformOrigin: 'left', opacity: fade(step.cdStart, 150), transform: `scaleX(${1 - Math.min(1, Math.max(0, now - step.cdStart) / t.countdownMs)})`}} />
				</div>
			) : null}
			{phase === 'answer' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: TOP}}>
					<div style={{fontSize: answerSize, fontWeight: 800, lineHeight: 1, letterSpacing: -answerSize * 0.03}}>{item.q.answer}</div>
					<div style={{fontSize: why.size, fontWeight: 500, lineHeight: 1.3, marginTop: 34, opacity: fade(reveal.whyStart)}}>{why.text}</div>
				</div>
			) : null}
			{phase === 'end' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: TOP, opacity: fade(t.endStart)}}>
					<div style={{fontSize: 156, fontWeight: 800, lineHeight: 1, letterSpacing: -4.5}}>Trubbo</div>
					<div style={{fontSize: 56, fontWeight: 600, lineHeight: 1.2, marginTop: 30}}>{copy.tagline}</div>
				</div>
			) : null}
		</AbsoluteFill>
	);
};
