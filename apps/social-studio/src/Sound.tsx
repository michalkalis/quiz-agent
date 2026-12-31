// "Guess the sound" reel (9:16): "Guess the sound" and a first taste of it, the question, the whole sound with a
// countdown, the answer. Here are the times and the audio; the picture is SoundPhoto.tsx.
import React from 'react';
import {Audio, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {COPY} from './copy';
import {f, ms} from './ReelParts';
import {PhotoLook} from './SoundPhoto';
import {soundTimeline} from './timing';
import type {SoundItem, SoundProps} from './types';

const COUNT_FROM = 3;

export const soundLengths = (it: SoundItem) => ({
	hookMs: it.clip.hook.ms,
	clipMs: it.clip.ms * it.clip.plays,
	noCount: it.noCount,
	questionMs: it.questionVoice?.ms ?? 0,
	answerMs: it.answerVoice?.ms ?? 0,
	questionChars: it.question.length,
	whyChars: it.explanation.length,
});

export const Sound: React.FC<SoundProps> = ({language, hook, items, source, introVoice, soundFirst}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const now = ms(frame, fps);
	const copy = COPY[language];
	const t = soundTimeline(items.map(soundLengths), introVoice?.ms, soundFirst);
	const k = Math.max(0, now >= t.end ? items.length - 1 : t.steps.findIndex((s) => now < s.end));
	const step = t.steps[k];
	const {clip, noCount} = items[k];
	const phase = now >= t.end ? 'end' : now >= step.reveal ? 'answer' : now >= step.question ? 'question' : 'hook';

	/** Loudness at a frame, whichever playing of the clip it falls into. */
	const raw = (fr: number) => {
		const at = ms(fr, fps);
		if (at < t.hookClipEnd) return at < t.hookClip ? 0 : (items[0].clip.levels[Math.floor(((at - t.hookClip + items[0].clip.hook.fromMs) / 1000) * fps)] ?? 0);
		const i = t.steps.findIndex((o) => at < o.end);
		if (i < 0) return 0;
		const c = items[i].clip;
		const heard = at - t.steps[i].listen;
		return heard >= 0 && heard < c.ms * c.plays ? (c.levels[Math.floor(((heard % c.ms) / 1000) * fps)] ?? 0) : 0;
	};
	/** Three frames up, nine down to nothing: a chirp seven times a second must not shake the picture. */
	const level = Math.max(...Array.from({length: 11}, (_, i) => i - 2).map((d) => (frame < d ? 0 : raw(frame - d) * (d < 0 ? 1 + d / 3 : 1 - d / 9))));
	const voice = (v: {src: string} | null | undefined, at: number, key: string) =>
		v ? (
			<Sequence key={key} from={f(at, fps)}>
				<Audio src={staticFile(v.src)} />
			</Sequence>
		) : null;

	const left = Math.ceil((step.reveal - now) / 1000);
	const listening = phase === 'question' && now >= step.listen;
	const counting = listening && left <= COUNT_FROM && !noCount;
	const since = (at: number) => frame - f(at, fps);
	const hookMs = t.hookClipEnd - t.hookClip;

	return (
		<>
			{voice(introVoice, 0, 'intro')}
			<Sequence from={f(t.hookClip, fps)} durationInFrames={f(hookMs, fps)}>
				<Audio src={staticFile(items[0].clip.src)} trimBefore={f(items[0].clip.hook.fromMs, fps)} volume={(fr) => interpolate(ms(fr, fps), [hookMs - 250, hookMs], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})} />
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
			<PhotoLook
				phase={phase}
				item={items[k]}
				opening={soundFirst && items.length === 1 ? null : (hook ?? copy.sound.title)}
				copy={copy}
				source={source ?? 'speaker'}
				of={items.length > 1 ? `${k + 1}/${items.length}` : null}
				level={level}
				listening={listening}
				heard={Math.max(0, now - step.listen) / (clip.ms * clip.plays)}
				count={counting ? Math.max(1, left) : null}
				frame={frame}
				since={{question: since(step.question), answer: since(step.reveal), why: since(step.why)}}
			/>
		</>
	);
};
