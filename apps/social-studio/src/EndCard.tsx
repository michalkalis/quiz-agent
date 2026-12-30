// End card shared by the Pinned launch reel and the AppDemo reel: the same card as the question reels (ReelParts), with
// an optional big word above it. No App Store badge: in a video nobody can tap it, and it repeated the line under it.
import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {TitleText} from './DemoCaptions';
import {EndCardBody} from './ReelParts';
import {INK, tintFor} from './theme';
import type {Language} from './types';

export const END_CARD_S = 3.2;

export const END_TINT = tintFor('science-nature');

export const Fade: React.FC<{frames: number; children: React.ReactNode; bg: string; out?: boolean}> = ({frames, children, bg, out = true}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const fadeIn = interpolate(frame, [0, fps * 0.25], [0, 1], {extrapolateRight: 'clamp'});
	const fadeOut = out ? interpolate(frame, [frames - fps * 0.2, frames], [1, 0], {extrapolateLeft: 'clamp'}) : 1;
	return <AbsoluteFill style={{background: bg, opacity: Math.min(fadeIn, fadeOut)}}>{children}</AbsoluteFill>;
};

/** The optional big word (AppDemo `endWord`), popping in just after the card. */
const EndWord: React.FC<{text: string; size: number}> = ({text, size}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const p = spring({frame: frame - Math.round(fps * 0.2), fps, config: {damping: 11, stiffness: 160}});
	// Centred optically: a trailing period (or similar) hangs right of the centred word; it carries almost no visual weight.
	const [, body, tail] = /^(.*?)([.,!?…]*)$/su.exec(text) ?? [text, text, ''];
	return (
		<div style={{opacity: Math.min(1, p * 1.5), color: INK, transform: `scale(${0.6 + 0.4 * p})`}}>
			<div style={{position: 'relative'}}>
				<TitleText text={body} size={size} />
				{tail ? (
					<div style={{position: 'absolute', left: '100%', top: 0}}>
						<TitleText text={tail} size={size} />
					</div>
				) : null}
			</div>
		</div>
	);
};

/** Fades in over whatever is underneath; place it in a Sequence of `frames` frames. */
export const EndCard: React.FC<{language: Language; frames: number; word?: string; wordSize?: number}> = ({language, frames, word, wordSize = 160}) => {
	return (
		<Fade frames={frames} bg={END_TINT.bg} out={false}>
			<EndCardBody language={language} color={INK}>
				{word ? <EndWord text={word} size={wordSize} /> : null}
			</EndCardBody>
		</Fade>
	);
};
