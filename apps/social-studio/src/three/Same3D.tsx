// "Say something out loud, just not what I say": three rounds, the monkey hides its pick on a board.
// The viewer plays with their voice, like in the app.
import React from 'react';
import {AbsoluteFill, Audio, interpolate, Sequence, staticFile, useCurrentFrame} from 'remotion';
import {INK, tintFor} from '../theme';
import {blinkAt, Caption, EndText, f, mouthAt, pop, ramp, useCanvasTexture} from './kit';
import {Monkey3D} from './Monkey3D';
import {Stage} from './Stage';
import type {SceneProps} from './types';

const TINTS = [tintFor('food-everyday'), tintFor('science-nature'), tintFor('geography-world')];
const OPEN = tintFor('sports');
const ROUNDS = [0, 1, 2];
const THINK = [66, 60, 60];

const lay = (p: SceneProps) => {
	let at = 5 + f(p.clips.rule.ms) + 8;
	const rounds = ROUNDS.map((i) => {
		const start = at;
		const think = start + 4 + f(p.clips[`q${i}`].ms) - 4;
		const reveal = think + THINK[i];
		at = reveal + f(p.clips[`a${i}`].ms) + 22;
		return {start, q: start + 4, think, reveal, end: at};
	});
	const end = at + f(p.clips.ask.ms) + 12;
	return {rule: 5, rounds, ask: at, end, total: end + 54};
};
export const sameFrames = (p: SceneProps) => lay(p).total;

const Board: React.FC<{words: string[]; round: number; flip: number}> = ({words, round, flip}) => {
	const face = (text: string, dark: boolean) => (c: CanvasRenderingContext2D) => {
		c.fillStyle = dark ? INK : '#FFFFFF';
		c.fillRect(0, 0, 1200, 640);
		c.fillStyle = dark ? '#FFFFFF' : INK;
		c.textAlign = 'center';
		let size = text === '?' ? 480 : 270;
		do c.font = `800 ${(size -= 8)}px "Rethink Sans"`;
		while (c.measureText(text).width > 1040);
		c.textBaseline = 'middle';
		c.fillText(text, 600, 335);
	};
	const front = useCanvasTexture(1200, 640, face('?', true), 'same-?');
	const a = useCanvasTexture(1200, 640, face(words[0], false), `same-${words[0]}`);
	const b = useCanvasTexture(1200, 640, face(words[1], false), `same-${words[1]}`);
	const c = useCanvasTexture(1200, 640, face(words[2], false), `same-${words[2]}`);
	const back = [a, b, c][round];
	return (
		<group position={[0, -2.82, 1.75]} rotation={[-0.1 - Math.PI * flip, 0, 0]}>
			<mesh castShadow>
				<boxGeometry args={[3.0, 1.6, 0.13]} />
				<meshStandardMaterial color={INK} roughness={0.6} />
			</mesh>
			{front ? (
				<mesh position={[0, 0, 0.07]}>
					<planeGeometry args={[2.96, 1.56]} />
					<meshStandardMaterial map={front} roughness={0.7} />
				</mesh>
			) : null}
			{back ? (
				<mesh position={[0, 0, -0.07]} rotation={[Math.PI, 0, 0]}>
					<planeGeometry args={[2.96, 1.56]} />
					<meshBasicMaterial map={back} toneMapped={false} />
				</mesh>
			) : null}
		</group>
	);
};

const Actor: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	const t = lay(p);
	const i = Math.max(0, t.rounds.findIndex((r) => frame < r.end));
	const done = frame >= t.ask;
	const r = t.rounds[done ? 2 : i];
	const flip = done ? 1 - ramp(frame, t.ask, t.ask + 8) : pop(frame, r.reveal - 3, 13);
	const thinking = ramp(frame, r.think, r.think + 8) * (1 - ramp(frame, r.reveal - 6, r.reveal));
	const smug = done ? 0 : ramp(frame, r.reveal + 8, r.reveal + 16);
	const laid = [{clip: p.clips.rule, at: t.rule}, {clip: p.clips.ask, at: t.ask}, ...t.rounds.flatMap((x, k) => [{clip: p.clips[`q${k}`], at: x.q}, {clip: p.clips[`a${k}`], at: x.reveal}])];
	// Whistles innocently while you think: eyes wander, the head sways to the clock.
	const sway = Math.sin(((frame - r.think) / 15) * Math.PI);
	const words = ROUNDS.map((k) => p.clips[`a${k}`].words.map((w) => w.text).join(' ').replace('.', ''));
	const finger = 1 - ramp(frame, t.rounds[0].start - 10, t.rounds[0].start);
	return (
		<Stage camera={[0, -0.6, 18.5]} lookAt={[0, -1.0, 0]} fov={36}>
			<Monkey3D
				position={[0, -0.72 + 0.1 * pop(frame, r.start, 7) * (frame < r.think ? 1 : 0), 0]}
				scale={1.2}
				pose={{
					mouth: mouthAt(frame, laid),
					gazeX: thinking * 0.9 * Math.sin((frame - r.think) * 0.09),
					gazeY: 0.75 * thinking,
					roll: 0.07 * sway * thinking + 0.08 * smug,
					yaw: 0.1 * Math.sin(frame * 0.07) * (1 - thinking),
					brow: 0.35 + 0.35 * thinking + 0.3 * smug,
					browTilt: -0.3 * smug,
					smile: 1 - 0.45 * thinking + 0.35 * smug,
					eyeOpen: Math.min(1 - 0.3 * smug, blinkAt(frame, [20, 52, ...t.rounds.flatMap((x) => [x.think + 28, x.reveal + 20])])),
					squash: 1 - 0.05 * Math.sin(Math.min(1, Math.max(0, (frame - r.reveal + 3) / 9)) * Math.PI),
					leftHand: [-1.42, -2.4, 1.45],
					rightHand: [1.42 + 0.35 * finger, -2.4 + (2.28 + 0.12 * Math.sin(frame * 0.5)) * finger, 1.45 - 0.3 * finger],
				}}
			/>
			<Board words={words} round={done ? 2 : i} flip={flip} />
		</Stage>
	);
};

export const Same3D: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	const t = lay(p);
	const i = t.rounds.findIndex((r) => frame >= r.start && frame < r.end);
	const r = t.rounds[i];
	// Each round's colour rises from the floor over the previous one.
	const layers = [{at: 0, bg: OPEN.bg}, ...t.rounds.map((x, k) => ({at: x.start, bg: TINTS[k].bg})), {at: t.ask, bg: OPEN.bg}];
	return (
		<AbsoluteFill style={{background: OPEN.bg}}>
			{layers.map(({at, bg}, k) =>
				frame < at ? null : <AbsoluteFill key={k} style={{background: bg, clipPath: at ? `circle(${ramp(frame, at, at + 9) * 135}% at 50% 62%)` : undefined}} />,
			)}
			{frame < t.end ? <Actor {...p} /> : null}
			<Sequence durationInFrames={t.rounds[0].start}>
				<Caption clip={p.clips.rule} color={INK} size={100} delay={t.rule} />
			</Sequence>
			{t.rounds.map((x, k) => (
				<Sequence key={k} from={x.q} durationInFrames={x.end - x.q}>
					<Caption clip={p.clips[`q${k}`]} color={TINTS[k].onBg} size={132} lines={1} top={300} />
				</Sequence>
			))}
			{r && frame >= r.think && frame < r.reveal ? (
				<div style={{position: 'absolute', top: 480, left: 240, right: 240, height: 34, borderRadius: 17, background: 'rgba(17,18,22,.18)'}}>
					<div style={{height: '100%', borderRadius: 17, background: TINTS[i].onBg, width: `${interpolate(frame, [r.think, r.reveal - 4], [100, 5], {extrapolateRight: 'clamp'})}%`}} />
				</div>
			) : null}
			<Sequence from={t.ask} durationInFrames={t.end - t.ask}>
				<Caption clip={p.clips.ask} color={INK} size={100} />
			</Sequence>
			<Sequence from={t.end}>
				<Outro {...p} />
			</Sequence>
			{[['rule', t.rule], ['ask', t.ask], ...t.rounds.flatMap((x, k) => [[`q${k}`, x.q], [`a${k}`, x.reveal]])].map(([k, at]) => (
				<Sequence key={k} from={at as number}>
					<Audio src={staticFile(p.clips[k as string].src)} />
				</Sequence>
			))}
			{t.rounds.map((x, k) => (
				<React.Fragment key={k}>
					{Array.from({length: Math.floor((x.reveal - x.think) / 15)}, (_, n) => (
						<Sequence key={n} from={x.think + n * 15}>
							<Audio src={staticFile(p.sfx.tick)} volume={0.3} />
						</Sequence>
					))}
					<Sequence from={x.reveal - 5}>
						<Audio src={staticFile(p.sfx.pop)} volume={0.45} />
					</Sequence>
				</React.Fragment>
			))}
			<Sequence from={t.end}>
				<Audio src={staticFile(p.sfx.win)} volume={0.35} />
			</Sequence>
		</AbsoluteFill>
	);
};

const Outro: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	return (
		<>
			<Stage camera={[0, -0.6, 18.5]} lookAt={[0, 0.5, 0]} fov={36}>
				<Monkey3D position={[0, -1.7 - (1 - pop(frame, 0, 10)) * 2.5, 0]} scale={1.22} pose={{smile: 1.3, brow: 0.5, eyeOpen: blinkAt(frame, [24]), roll: 0.06, rightHand: [1.95 + 0.25 * Math.sin(frame * 0.42), -0.5, 0.9], leftHand: [-1.55, -2.95, 0.95]}} />
			</Stage>
			<EndText language={p.language} color={INK} />
		</>
	);
};
