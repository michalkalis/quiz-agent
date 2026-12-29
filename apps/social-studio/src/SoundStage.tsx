// What the sound comes out of in a "guess the sound" reel: a box that will not stay shut.
// Everything that moves here follows the loudness of the clip, so it stands still when nothing plays.
import React from 'react';
import {FONT, INK} from './theme';

const PAPER = '#F4EFE8';
const NAVY = '#1D2360';

/** The second colour of the picture, picked to jump out of the background. */
const SECOND: Record<string, {fill: string; shade: string; on: string}> = {
	'#2C45F5': {fill: '#FFD23F', shade: '#F5B800', on: INK},
	'#FF6B2C': {fill: '#2C45F5', shade: '#1A2FC4', on: '#FFFFFF'},
	'#3FE0AE': {fill: '#D42A72', shade: '#A91F5A', on: '#FFFFFF'},
	'#FFD23F': {fill: '#2C45F5', shade: '#1A2FC4', on: '#FFFFFF'},
	'#D42A72': {fill: '#FFD23F', shade: '#F5B800', on: INK},
	'#7052F5': {fill: '#FFD23F', shade: '#F5B800', on: INK},
	'#A3E635': {fill: '#7052F5', shade: '#5638D6', on: '#FFFFFF'},
};
export const secondOf = (bg: string) => SECOND[bg] ?? SECOND['#2C45F5'];

const wedge = (cx: number, cy: number, r: number, from: number, to: number) =>
	`M${cx} ${cy} L${cx + r * Math.cos(from)} ${cy + r * Math.sin(from)} L${cx + r * Math.cos(to)} ${cy + r * Math.sin(to)} Z`;

/** Poster rays over the whole frame, turning only while there is sound. */
export const Rays: React.FC<{cy: number; color: string; turn: number; n?: number}> = ({cy, color, turn, n = 14}) => (
	<svg width={1080} height={1920} style={{position: 'absolute', inset: 0}}>
		{Array.from({length: n}, (_, i) => {
			const a = ((i + turn) * 2 * Math.PI) / n;
			return <path key={i} d={wedge(540, cy, 1700, a, a + Math.PI / n)} fill={color} />;
		})}
	</svg>
);

/** Paper starburst behind the drawing of the answer. */
export const Burst: React.FC<{cx: number; cy: number; r: number; scale: number}> = ({cx, cy, r, scale}) => {
	const n = 18;
	const points = Array.from({length: n * 2}, (_, i) => {
		const a = (i * Math.PI) / n;
		const q = i % 2 ? r * 0.86 : r;
		return `${q * Math.cos(a)},${q * Math.sin(a)}`;
	}).join(' ');
	return (
		<svg width={1080} height={1920} style={{position: 'absolute', inset: 0}}>
			<polygon points={points} transform={`translate(${cx} ${cy}) scale(${scale}) rotate(${(1 - scale) * 40})`} fill={PAPER} stroke={PAPER} strokeWidth={24} strokeLinejoin="round" />
		</svg>
	);
};

/** `level(ago)`: loudness now, or `ago` frames earlier. `sign`: what is written on the front. `open`: 0 shut to 1 lid gone. */
type BoxProps = {bg: string; level: (ago: number) => number; frame: number; sign: string; signScale: number; open: number};

const BOX = {x: 215, y: 1035, w: 650, h: 390};
export const Box: React.FC<BoxProps> = ({bg, level, frame, sign, signScale, open}) => {
	const c = secondOf(bg);
	const now = level(0);
	const shake = Math.sin(frame * 2.3) * now;
	const lift = now * 74;
	const tilt = Math.sin(frame * 1.1) * now * 7;
	const {x, y, w, h} = BOX;
	const mid = x + w / 2;
	const arcs = [0, 1, 2].map((i) => ({r: 120 + i * 74, o: Math.min(1, level(2 + i * 3) * 1.6)}));
	return (
		<svg width={1080} height={1920} style={{position: 'absolute', inset: 0}}>
			<ellipse cx={mid} cy={y + h + 4} rx={w * 0.6} ry={26} fill={NAVY} opacity={0.35} />
			<g transform={`translate(${shake * 12} 0) rotate(${shake * 1.6} ${mid} ${y + h})`}>
				{[-1, 1].map((side) => (
					<g key={side} transform={`translate(${mid + side * (w / 2 + 6)} ${y - 40}) scale(${side} 1) rotate(-24)`} fill="none" stroke={PAPER} strokeWidth={24} strokeLinecap="round">
						{arcs.slice(0, 2).map(({r, o}) => (
							<path key={r} d={`M${r * 0.72} ${-r * 0.6} A${r} ${r} 0 0 1 ${r * 0.72} ${r * 0.6}`} opacity={o} />
						))}
					</g>
				))}
				{/* the dark inside, seen whenever the lid is up */}
				<rect x={x + 14} y={y - 78} width={w - 28} height={120} rx={14} fill={NAVY} opacity={open > 0 ? 1 - open : 1} />
				<rect x={x} y={y} width={w} height={h} rx={30} fill={c.fill} />
				<path d={`M${x + w - 120} ${y} H${x + w - 30} Q${x + w} ${y} ${x + w} ${y + 30} V${y + h - 30} Q${x + w} ${y + h} ${x + w - 30} ${y + h} H${x + w - 120} Z`} fill={c.shade} />
				<text x={mid} y={y + h / 2 + 118} textAnchor="middle" fontFamily={FONT} fontWeight={800} fontSize={340} fill={c.on} transform={`translate(${mid} ${y + h / 2}) scale(${signScale}) translate(${-mid} ${-y - h / 2})`}>
					{sign}
				</text>
				<g transform={`translate(${open * 520} ${-lift - open * 900}) rotate(${tilt + open * 120} ${mid} ${y - 40})`} opacity={open > 0.95 ? 0 : 1}>
					<rect x={x - 34} y={y - 86} width={w + 68} height={104} rx={28} fill={PAPER} />
					<path d={`M${x + w - 120} ${y - 86} H${x + w + 6} Q${x + w + 34} ${y - 86} ${x + w + 34} ${y - 58} V${y - 10} Q${x + w + 34} ${y + 18} ${x + w + 6} ${y + 18} H${x + w - 120} Z`} fill="#DDD3C6" />
				</g>
			</g>
		</svg>
	);
};
