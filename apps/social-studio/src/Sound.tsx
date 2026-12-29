// "Guess the sound" reel (9:16). The sound opens the video under the series name, so it is clear at once that you
// listen and guess; then the question, the whole sound again with a countdown, the answer jumping out with its drawing.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {COPY} from './copy';
import {fitWhy} from './fitWhy';
import {Monkey} from './Monkey';
import {SAFE, f, ms} from './ReelParts';
import {SoundArt} from './SoundArt';
import {PhotoLook} from './SoundPhoto';
import {Box, Burst, Rays, secondOf} from './SoundStage';
import {FONT, INK, SURF, tintFor} from './theme';
import {soundTimeline} from './timing';
import type {SoundItem, SoundProps} from './types';

const LEFT = SAFE.left;
const WIDTH = 1080 - SAFE.left - (SAFE.right - 50);
/** Drawings that need their own colour whatever the background is (a green jaguar reads wrong). */
const ART_ACCENT: Record<string, string> = {jaguar: '#FF9A3D', cheetah: '#FFD23F'};
const COUNT_FROM = 3;

/** ľ, ď and ť run into a tall next letter at display size ("Koľko" read as "Kolko"), so they get a little room. */
const Big: React.FC<{text: string}> = ({text}) => (
	<>
		{text.split(/([ľďť])(?=[bdfhkltíľ])/u).map((part, i) => (i % 2 ? <span key={i} style={{marginRight: '0.07em'}}>{part}</span> : part))}
	</>
);

/** Loudspeaker drawn in the house line; its waves follow the sound. */
const SpeakerIcon: React.FC<{size: number; color: string; level: number}> = ({size, color, level}) => (
	<svg viewBox="0 0 48 40" width={(size * 48) / 40} height={size} style={{flexShrink: 0}}>
		<path d="M4 14 H11 L21 5 V35 L11 26 H4 Z" fill={color} stroke={color} strokeWidth={4} strokeLinejoin="round" />
		<path d="M29 13 a10 10 0 0 1 0 14" fill="none" stroke={color} strokeWidth={4.5} strokeLinecap="round" opacity={0.35 + 0.65 * Math.min(1, level * 2)} />
		<path d="M36 6 a20 20 0 0 1 0 28" fill="none" stroke={color} strokeWidth={4.5} strokeLinecap="round" opacity={0.35 + 0.65 * Math.min(1, level * 1.2)} />
	</svg>
);

/** The clip as bars, like a voice message: what has played is solid. */
const Wave: React.FC<{bars: number[]; progress: number; height: number}> = ({bars, progress, height}) => (
	<div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height, flex: 1}}>
		{bars.map((b, i) => (
			<div key={i} style={{width: 8, borderRadius: 4, height: Math.max(8, b * height), background: SURF, opacity: i / bars.length < progress ? 1 : 0.35}} />
		))}
	</div>
);

export const soundLengths = (it: SoundItem) => ({
	hookMs: it.clip.hook.ms,
	clipMs: it.clip.ms * it.clip.plays,
	questionMs: it.questionVoice?.ms ?? 0,
	answerMs: it.answerVoice?.ms ?? 0,
	questionChars: it.question.length,
	whyChars: it.explanation.length,
});

export const Sound: React.FC<SoundProps> = ({language, hook, items, look}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const now = ms(frame, fps);
	const copy = COPY[language];
	const t = soundTimeline(items.map(soundLengths));
	const k = Math.max(0, now >= t.end ? items.length - 1 : t.steps.findIndex((s) => now < s.end));
	const step = t.steps[k];
	const {question, answer, explanation, art, clip, credit, noCount, tint: category} = items[k];
	const tint = tintFor(category);
	const second = secondOf(tint.bg);
	const enter = (at: number, damping = 18) => spring({frame: frame - f(at, fps), fps, config: {damping, mass: 0.7}});
	const phase = now >= t.end ? 'end' : now >= step.reveal ? 'answer' : now >= step.question ? 'question' : 'hook';

	/** Loudness at a frame, whichever playing of the clip it falls into; falls off over a few frames so it does not flicker. */
	const raw = (fr: number) => {
		const at = ms(fr, fps);
		if (at < t.hookClipEnd) return items[0].clip.levels[Math.floor(((at + items[0].clip.hook.fromMs) / 1000) * fps)] ?? 0;
		const i = t.steps.findIndex((o) => at < o.end);
		if (i < 0) return 0;
		const c = items[i].clip;
		const heard = at - t.steps[i].listen;
		return heard >= 0 && heard < c.ms * c.plays ? (c.levels[Math.floor(((heard % c.ms) / 1000) * fps)] ?? 0) : 0;
	};
	const level = (ago: number) => (phase === 'end' ? 0 : Math.max(...[0, 1, 2, 3, 4].map((d) => (frame - ago - d < 0 ? 0 : raw(frame - ago - d) * 0.78 ** d))));
	let turn = 0;
	for (let fr = 0; fr <= frame; fr++) turn += raw(fr) * 0.012;

	const titleSize = Math.min(...copy.sound.title.map((line) => fitWhy(line, {width: WIDTH, maxLines: 1, size: 250, minSize: 120, weight: 800}).size));
	const hookSize = fitWhy(hook ?? '', {width: WIDTH - 130, maxLines: 1, size: 78, minSize: 50, weight: 700}).size;
	const questionSize = fitWhy(question, {width: WIDTH - 104, maxLines: 5, size: 68, minSize: 50, weight: 700}).size;
	const answerSize = fitWhy(answer, {width: WIDTH - 112, maxLines: 1, size: 170, minSize: 60, weight: 800}).size;
	const why = fitWhy(explanation, {width: WIDTH - 112, maxLines: 6, size: 54, minSize: 38, weight: 600});
	const voice = (v: {src: string} | null, at: number, key: string) =>
		v ? (
			<Sequence key={key} from={f(at, fps)}>
				<Audio src={staticFile(v.src)} />
			</Sequence>
		) : null;

	const left = Math.ceil((step.reveal - now) / 1000);
	const counting = phase === 'question' && now >= step.listen && left <= COUNT_FROM && !noCount;
	const listening = phase === 'question' && now >= step.listen;
	const sign = counting ? String(Math.max(1, left)) : '?';
	const reveal = phase === 'answer' ? enter(step.reveal, 13) : 0;

	const audio = (
		<>
			<Sequence durationInFrames={f(t.hookClipEnd, fps)}>
				<Audio src={staticFile(items[0].clip.src)} trimBefore={f(items[0].clip.hook.fromMs, fps)} volume={(fr) => interpolate(ms(fr, fps), [t.hookClipEnd - 250, t.hookClipEnd], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})} />
			</Sequence>
			{items.map((it, i) => (
				<React.Fragment key={it.clip.src}>
					{Array.from({length: it.clip.plays}, (_, n) => (
						<Sequence key={n} from={f(t.steps[i].listen + n * it.clip.ms, fps)} durationInFrames={f(it.clip.ms, fps)}>
							<Audio src={staticFile(it.clip.src)} />
						</Sequence>
					))}
					{voice(it.questionVoice, t.steps[i].questionVoice, 'q')}
					{voice(it.answerVoice, t.steps[i].answerVoice, 'a')}
				</React.Fragment>
			))}
		</>
	);
	if (look === 'photo') {
		const heard = Math.max(0, now - step.listen) / (clip.ms * clip.plays);
		return (
			<AbsoluteFill style={{fontFamily: FONT}}>
				{audio}
				<PhotoLook
					c={{phase, item: items[k], opening: hook ?? question, on: copy.sound.on, listenLabel: copy.sound.listen, tagline: copy.tagline, soon: copy.soon, level, listening, heard, count: counting ? Math.max(1, left) : null, since: {question: frame - f(step.question, fps), listen: frame - f(step.listen, fps), answer: frame - f(step.reveal, fps), why: frame - f(step.why, fps), end: frame - f(t.end, fps)}}}
				/>
			</AbsoluteFill>
		);
	}

	return (
		<AbsoluteFill style={{backgroundColor: tint.bg, fontFamily: FONT, color: tint.onBg, overflow: 'hidden'}}>
			{audio}

			<Rays cy={phase === 'answer' ? 720 : 1100} color={tint.deep} turn={turn} />

			{phase === 'hook' || phase === 'question' || (phase === 'answer' && reveal < 0.95) ? (
				<div style={{opacity: phase === 'answer' ? 1 - reveal : 1}}>
					<Box
						bg={tint.bg}
						level={level}
						frame={frame}
						sign={sign}
						signScale={counting ? 1.35 - 0.35 * spring({frame: frame - f(step.reveal - left * 1000, fps), fps, config: {damping: 14, mass: 0.5}}) : 1}
						open={reveal}
					/>
					{phase !== 'answer' ? (
						<div style={{position: 'absolute', left: 50, top: 1130, transform: `rotate(${-6 + level(0) * 5}deg)`}}>
							<Monkey size={250} mood="thinking" headphones />
						</div>
					) : null}
				</div>
			) : null}

			{phase === 'hook' ? (
				<>
					<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: 235, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
						<div style={{fontSize: titleSize, fontWeight: 800, lineHeight: 0.9, letterSpacing: '-0.03em', textAlign: 'center'}}>
							{copy.sound.title.map((line) => (
								<div key={line}>
									<Big text={line} />
								</div>
							))}
						</div>
						{hook ? (
						<div style={{marginTop: 44, background: SURF, color: INK, borderRadius: 34, padding: '20px 44px 24px', fontSize: hookSize, fontWeight: 700, letterSpacing: -1, whiteSpace: 'nowrap', transform: 'rotate(-3deg)'}}>
							<Big text={hook} />
						</div>
						) : null}
					</div>
					<div style={{position: 'absolute', left: 0, right: 0, top: 1385, display: 'flex', justifyContent: 'center'}}>
						<div style={{display: 'flex', alignItems: 'center', gap: 26, background: INK, color: SURF, borderRadius: 70, padding: '24px 50px 26px', fontSize: 60, fontWeight: 800}}>
							<SpeakerIcon size={60} color={SURF} level={level(0)} />
							{copy.sound.on}
						</div>
					</div>
				</>
			) : null}

			{phase === 'question' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: 235, display: 'flex', flexDirection: 'column', gap: 26}}>
					<div style={{position: 'relative', background: SURF, color: INK, borderRadius: 44, padding: '42px 52px 48px', opacity: Math.min(1, enter(step.question) * 1.5), transform: `translateY(${(1 - enter(step.question)) * 60}px)`}}>
						<div style={{fontSize: questionSize, fontWeight: 700, lineHeight: 1.16, letterSpacing: -0.8, textWrap: 'pretty'}}><Big text={question} /></div>
						{items.length > 1 ? (
							<div style={{position: 'absolute', right: 34, top: -48, background: second.fill, color: second.on, borderRadius: 40, padding: '8px 28px 10px', fontSize: 48, fontWeight: 800, transform: 'rotate(4deg)'}}>
								{k + 1}/{items.length}
							</div>
						) : null}
					</div>
					{listening ? (
						<div style={{display: 'flex', alignItems: 'center', gap: 30, background: INK, color: SURF, borderRadius: 60, padding: '0 46px', height: 120, fontSize: 58, fontWeight: 800, transform: `scale(${0.8 + 0.2 * enter(step.listen, 12)})`}}>
							<SpeakerIcon size={58} color={SURF} level={level(0)} />
							{now - step.listen < clip.ms * clip.plays ? copy.sound.listen : copy.sound.guess}
							<Wave bars={Array.from({length: clip.plays}, () => clip.bars.filter((_, i) => i % clip.plays === 0)).flat()} progress={(now - step.listen) / (clip.ms * clip.plays)} height={72} />
						</div>
					) : null}
				</div>
			) : null}

			{phase === 'answer' ? (
				<>
					<Burst cx={540} cy={760} r={430} scale={reveal} />
					<div style={{position: 'absolute', left: 540 - 400, top: 760 - 225, transform: `translateY(${(1 - reveal) * 420}px) scale(${0.4 + 0.6 * reveal})`}}>
						<SoundArt name={art} accent={ART_ACCENT[art] ?? tint.bg} width={800} />
					</div>
					<div style={{position: 'absolute', left: 0, right: 0, top: 225, display: 'flex', justifyContent: 'center'}}>
						<div style={{background: SURF, color: INK, borderRadius: 48, padding: '18px 56px 32px', fontSize: answerSize, fontWeight: 800, lineHeight: 1.05, letterSpacing: '-0.03em', whiteSpace: 'nowrap', transform: `rotate(-3deg) scale(${0.6 + 0.4 * reveal})`}}><Big text={answer} /></div>
					</div>
					<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: 1045, boxSizing: 'border-box', background: second.fill, color: second.on, borderRadius: 40, padding: '40px 56px 46px', opacity: Math.min(1, enter(step.why) * 1.5), transform: `translateY(${(1 - enter(step.why)) * 80}px)`}}>
						<div style={{fontSize: why.size, fontWeight: 600, lineHeight: 1.22}}>{why.text}</div>
						{credit ? <div style={{fontSize: 24, fontWeight: 500, marginTop: 20}}>{credit}</div> : null}
					</div>
				</>
			) : null}

			{phase === 'end' ? (
				<div style={{position: 'absolute', left: LEFT, width: WIDTH, top: SAFE.top + 130, textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', opacity: Math.min(1, enter(t.end) * 2)}}>
					<div style={{width: 460, height: 460, borderRadius: 230, background: second.fill, display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
						<Monkey size={330} mood="happy" delay={f(t.end, fps)} headphones />
					</div>
					<div style={{fontSize: 170, fontWeight: 800, letterSpacing: '-0.03em', lineHeight: 1, marginTop: 40}}>Trubbo</div>
					<div style={{fontSize: 64, fontWeight: 700, lineHeight: 1.1, marginTop: 20}}>{copy.tagline}</div>
					<div style={{background: INK, color: SURF, borderRadius: 60, padding: '20px 46px 24px', fontSize: 46, fontWeight: 700, marginTop: 40}}>{copy.soon}</div>
				</div>
			) : null}
		</AbsoluteFill>
	);
};
