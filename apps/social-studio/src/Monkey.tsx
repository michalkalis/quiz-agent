// The mascot from the master SVG, with code-only motion: a slow bob, a blink
// every ~2.6 s, eyes that drift up while "thinking", a small hop when happy.
import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {MASCOT_BODY, MASCOT_FACE, MASCOT_VIEWBOX} from './brand/mascot-parts';
import {eyeOpenAt} from './timing';

export type Mood = 'idle' | 'thinking' | 'happy';

const PUPILS = [
	{cx: 81, cy: 103},
	{cx: 123, cy: 103},
];

/** Drawn over the ears of the master SVG (sound reels: "you listen here"). */
const Headphones = () => (
	<g>
		<path d="M26 96 C26 38 60 10 100 10 C140 10 174 38 174 96" fill="none" stroke="#111216" strokeWidth={11} strokeLinecap="round" />
		<rect x={12} y={84} width={27} height={50} rx={13} fill="#111216" />
		<rect x={161} y={84} width={27} height={50} rx={13} fill="#111216" />
		<rect x={18} y={96} width={7} height={26} rx={3.5} fill="#FFFFFF" />
		<rect x={175} y={96} width={7} height={26} rx={3.5} fill="#FFFFFF" />
	</g>
);

export const Monkey: React.FC<{size: number; mood?: Mood; delay?: number; headphones?: boolean}> = ({size, mood = 'idle', delay = 0, headphones = false}) => {
	const frame = useCurrentFrame() - delay;
	const {fps} = useVideoConfig();
	const t = frame / fps;

	const bob = Math.sin(t * Math.PI * (mood === 'thinking' ? 0.9 : 0.6)) * size * 0.018;
	const hop = mood === 'happy' ? -Math.abs(Math.sin(Math.min(t, 0.9) * Math.PI * 2.2)) * size * 0.06 * Math.max(0, 1 - t / 0.9) : 0;
	const tilt = mood === 'thinking' ? Math.sin(t * Math.PI * 0.45) * 4 : 0;

	// Timed in seconds so stills (fps 1) never catch a blink.
	const blink = eyeOpenAt(t);

	// Thinking: gaze drifts up and side to side.
	const gx = mood === 'thinking' ? Math.sin(t * Math.PI * 0.5) * 3 : 0;
	const gy = mood === 'thinking' ? -3.2 : mood === 'happy' ? -0.8 : 0;

	const [, , vw, vh] = MASCOT_VIEWBOX.split(' ').map(Number);
	return (
		<svg
			viewBox={MASCOT_VIEWBOX}
			width={size}
			height={(size * vh) / vw}
			style={{transform: `translateY(${bob + hop}px) rotate(${tilt}deg)`, overflow: 'visible'}}
		>
			<g dangerouslySetInnerHTML={{__html: MASCOT_BODY}} />
			{PUPILS.map((p) => (
				<g key={p.cx} transform={`translate(${p.cx + gx} ${p.cy + gy}) scale(1 ${blink})`}>
					<circle r={9.5} fill="#2B1A12" />
					<circle cx={3.3} cy={-3.8} r={3} fill="#FFFFFF" />
				</g>
			))}
			<g dangerouslySetInnerHTML={{__html: MASCOT_FACE}} />
			{headphones ? <Headphones /> : null}
		</svg>
	);
};
