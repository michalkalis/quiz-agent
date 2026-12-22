// The mascot as the host of a video, standing big at the bottom. `flat` and `plush` get the same place,
// the same height and the same cues; only the drawing differs.
import React from 'react';
import {Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Monkey, type Mood} from '../Monkey';
import type {Host as HostKind} from '../types';
import {HOST_FPS, JOY_LOOP, LOOP, MOUTHS, MOVE} from './poses';

export type Act = 'joy' | 'talk' | 'think';
export type Cue = {at: number; act: Act};

/** Side of the square the plush mascot is drawn in; the figure fills about 72 % of its height. */
const BOX = 940;
const FIGURE = 670;

const mouthFor = (level: number) => (level < 0.12 ? 0 : level < 0.4 ? 1 : level < 0.72 ? 2 : 3);

/** `level`: how loud the voice is now (0 = silent). */
export const HostFigure: React.FC<{kind: HostKind; cues: Cue[]; level: number; left: number; bottom: number}> = ({kind, cues, level, left, bottom}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const now = (frame / fps) * 1000;
	let k = 0;
	while (k + 1 < cues.length && now >= cues[k + 1].at) k++;
	const cue = cues[k];
	const since = Math.max(0, now - cue.at);
	// A small squash and stretch at every change of pose.
	const pop = interpolate(since, [0, 90, 220, 340], [1, 0.965, 1.02, 1], {extrapolateRight: 'clamp'});
	const shift = k === 0 ? 1 : pop;
	const box: React.CSSProperties = {position: 'absolute', left, bottom, transformOrigin: '50% 92%', transform: `translateX(-50%) scale(${2 - shift}, ${shift})`};

	if (kind === 'flat') {
		const mood: Mood = cue.act === 'joy' ? 'happy' : cue.act === 'think' ? 'thinking' : 'idle';
		return (
			<div style={{...box, marginBottom: 80}}>
				<div style={{position: 'absolute', left: '14%', right: '14%', bottom: -26, height: 52, borderRadius: '50%', background: 'radial-gradient(closest-side, rgba(40,20,10,.30), rgba(40,20,10,0))'}} />
				<Monkey size={(FIGURE * 158) / 178} mood={mood} delay={Math.round((cue.at / 1000) * fps)} />
			</div>
		);
	}

	const n = Math.floor((since / 1000) * HOST_FPS);
	const from = k > 0 ? cues[k - 1].act : cue.act;
	const change = `${from}2${cue.act}`;
	const known = ['joy2talk', 'talk2think', 'think2joy'];
	const back = known.includes(`${cue.act}2${from}`);
	let name: string;
	if (from !== cue.act && n < MOVE && (known.includes(change) || back)) name = back ? `${cue.act}2${from}-${MOVE - 1 - n}` : `${change}-${n}`;
	else {
		const i = from === cue.act ? n : n - MOVE;
		name = cue.act === 'joy' ? `joy-${i % JOY_LOOP}` : cue.act === 'think' ? `think-${i % LOOP}` : `talk-${mouthFor(level) % MOUTHS.length}-${i % LOOP}`;
	}
	return <Img src={staticFile(`host/${name}.webp`)} style={{...box, width: BOX, height: BOX}} />;
};
