// A skit: the monkey asks, the player guesses wrong, the monkey stares, the koala gets its mugshot.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame, interpolate} from 'remotion';
import {tintFor, INK} from '../theme';
import {blinkAt, Caption, EndText, f, Koala, mouthAt, PlayerBubble, pop, ramp, useCanvasTexture} from './kit';
import {Ball, Monkey3D, type Vec3} from './Monkey3D';
import {Stage} from './Stage';
import type {SceneProps} from './types';

const lay = (p: SceneProps) => {
	const q = 6;
	const guess = q + f(p.clips.q.ms) + 34;
	const no = guess + f(p.clips.guess.ms) + 44; // the stare
	const shot = no + f(p.clips.no.ms) + 8;
	const a = shot + 9;
	const why = a + f(p.clips.a.ms) + 5;
	const end = why + f(p.clips.why.ms) + 14;
	return {q, guess, no, shot, a, why, end, total: end + 58};
};
export const koalaFrames = (p: SceneProps) => lay(p).total;
const mint = tintFor('science-nature');
const mix3 = (a: Vec3, b: Vec3, t: number): Vec3 => [0, 1, 2].map((i) => a[i] + (b[i] - a[i]) * t) as Vec3;

const Host: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	const t = lay(p);
	const w = (i: number) => t.q + f(p.clips.q.words[i].startMs);
	const mouth = mouthAt(frame, [{clip: p.clips.q, at: t.q}, {clip: p.clips.no, at: t.no}]);
	// "apes and monkeys": it checks its own hand; "fingerprints": shows the fingers to the camera.
	const look = ramp(frame, w(1), w(2) + 4) * (1 - ramp(frame, w(5) - 2, w(6) + 4));
	const show = ramp(frame, w(7), w(8) + 4) * (1 - ramp(frame, t.guess - 28, t.guess - 14));
	const stare = ramp(frame, t.guess + f(p.clips.guess.ms) - 6, t.guess + f(p.clips.guess.ms) + 2);
	const down: Vec3 = [1.55, -2.95, 0.95];
	let right = mix3(down, [1.35, -0.75, 1.5], look);
	right = mix3(right, [1.75, -0.35, 1.3], show);
	const wiggle = show * Math.sin(frame * 0.75) * 0.08;
	const breathe = Math.sin(frame * 0.09) * 0.006;
	const wait = ramp(frame, t.guess - 28, t.guess - 16) * (1 - stare);
	const push = ramp(frame, t.guess + f(p.clips.guess.ms) + 10, t.no + 4);
	return (
		<Stage camera={[0, -1.1 + push * 0.35, 18.5 - push * 5]} lookAt={[0, -0.95 + push * 0.25, 0]} fov={36}>
			<Monkey3D
				position={[0, -1.55 + 0.2 * pop(frame + 8, 0) - 0.2, 0]}
				scale={1.22}
				pose={{
					mouth,
					yaw: 0.32 * look + 0.05 * Math.sin(frame * 0.08) * (1 - stare),
					pitch: 0.1 * look - 0.06 * mouth,
					roll: 0.05 * Math.sin(frame * 0.06) * (1 - stare) - 0.12 * wait,
					gazeX: 0.9 * look + 0.0 * show,
					gazeY: -0.6 * look + 0.5 * wait,
					brow: 0.5 * show + 0.7 * wait - 0.75 * stare,
					browTilt: -0.35 * stare,
					eyeOpen: Math.min(blinkAt(frame, [w(3), w(9), t.no - 14], 6), 1 - 0.42 * stare),
					eyeSize: 1 + 0.08 * wait,
					smile: 1.1 - 0.62 * stare,
					squash: 1 + breathe,
					rightHand: [right[0] + wiggle, right[1], right[2]],
					leftHand: mix3([-1.55, -2.95, 0.95], [-1.35, -3.0, 1.15], show),
				}}
			/>
		</Stage>
	);
};

/** Police height chart: lines with heights, the brand's cobalt on pale. */
const Chart: React.FC = () => {
	const tex = useCanvasTexture(1600, 2000, (c) => {
		c.fillStyle = '#EEF0F6';
		c.fillRect(0, 0, 1600, 2000);
		c.font = '800 84px "Rethink Sans"';
		for (let i = 0; i < 12; i++) {
			const y = 110 + i * 165;
			c.fillStyle = '#2C45F5';
			c.fillRect(0, y, 1600, i % 2 ? 7 : 16);
			if (i % 2 === 0) for (const x of [70, 1390]) c.fillText(String(110 - i * 5), x, y - 20);
		}
	}, 'chart');
	return tex ? (
		<mesh position={[0, 0.8, -2.4]} receiveShadow>
			<planeGeometry args={[14.4, 18]} />
			<meshStandardMaterial map={tex} roughness={1} />
		</mesh>
	) : null;
};
const Board: React.FC<{position: Vec3}> = ({position}) => {
	const tex = useCanvasTexture(1200, 760, (c) => {
		c.fillStyle = '#111216';
		c.fillRect(0, 0, 1200, 760);
		c.fillStyle = '#FFFFFF';
		c.font = '800 210px "Rethink Sans"';
		c.textAlign = 'center';
		c.fillText('KOALA', 600, 240);
				
		// a fingerprint: nested broken arcs
		c.strokeStyle = '#3FE0AE';
		c.lineWidth = 15;
		c.lineCap = 'round';
		for (let i = 0; i < 7; i++) {
			c.beginPath();
			c.ellipse(600, 540, 18 + i * 25, 26 + i * 32, 0.1, Math.PI * (0.98 - (i % 3) * 0.13), Math.PI * (2.06 + (i % 2) * 0.24));
			c.stroke();
		}
	}, 'board');
	return (
		<group position={position} rotation={[-0.12, 0, 0]}>
			<mesh castShadow>
				<boxGeometry args={[3.0, 1.9, 0.14]} />
				<meshStandardMaterial color={INK} roughness={0.6} />
			</mesh>
			{tex ? (
				<mesh position={[0, 0, 0.075]}>
					<planeGeometry args={[2.94, 1.86]} />
					<meshStandardMaterial map={tex} roughness={0.7} />
				</mesh>
			) : null}
			{[-1, 1].map((s) => (
				<group key={s} position={[s * 1.46, -0.35, 0.1]}>
					<Ball p={[0, 0, 0]} s={[0.32, 0.3, 0.24]} color="#8E97A6" />
					{[-0.16, 0, 0.16].map((y) => (
						<Ball key={y} p={[-s * 0.2, y, 0.15]} s={[0.2, 0.08, 0.09]} color="#6F7888" />
					))}
				</group>
			))}
		</group>
	);
};

const Mugshot: React.FC<SceneProps> = (p) => {
	const t = lay(p);
	const frame = useCurrentFrame() + t.shot;
	// Front, then the classic turn to the side, then back with a glance.
	const turn = pop(frame, t.why + f(p.clips.why.words[5].startMs), 15) - pop(frame, t.why + f(p.clips.why.words[9].startMs), 15);
	const drop = pop(frame, t.shot, 9);
	return (
		<Stage camera={[0, -0.9, 17.5]} lookAt={[0, -0.55, 0]} fov={36} floorY={null}>
			<Chart />
			<Koala position={[0, -0.95 - (1 - drop) * 1.4, 0]} yaw={-1.25 * turn} scale={1.25} blink={blinkAt(frame, [t.shot + 3, t.shot + 26, t.why + 40, t.why + 96])}>
				<Board position={[0, -2.35, 1.35]} />
			</Koala>
		</Stage>
	);
};

const Outro: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	return (
		<AbsoluteFill style={{background: mint.bg}}>
			<Stage camera={[0, -0.6, 18.5]} lookAt={[0, 0.5, 0]} fov={36}>
				<Monkey3D
					position={[0, -1.7 - (1 - pop(frame, 0, 10)) * 2.5, 0]}
					scale={1.22}
					pose={{smile: 1.3, brow: 0.5, eyeOpen: blinkAt(frame, [24]), roll: 0.06, rightHand: [1.95 + 0.25 * Math.sin(frame * 0.42), -0.5, 0.9], leftHand: [-1.55, -2.95, 0.95]}}
				/>
			</Stage>
			<EndText language={p.language} color={mint.onBg} />
		</AbsoluteFill>
	);
};

export const Koala3D: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	const t = lay(p);
	const flashes = [t.shot, t.why + f(p.clips.why.words[6].startMs) + 6];
	const flash = Math.max(...flashes.map((at) => (frame < at ? 0 : interpolate(frame - at, [0, 2, 11], [1, 0.9, 0], {extrapolateRight: 'clamp'}))));
	return (
		<AbsoluteFill style={{background: mint.bg}}>
			<Sequence durationInFrames={t.shot}>
				<Host {...p} />
			</Sequence>
			<Sequence from={t.shot} durationInFrames={t.end - t.shot}>
				<AbsoluteFill style={{background: '#EEF0F6'}}>
					<Mugshot {...p} />
				</AbsoluteFill>
			</Sequence>
			<Sequence from={t.end}>
				<Outro {...p} />
			</Sequence>
			<Sequence durationInFrames={t.guess}>
				<Caption clip={p.clips.q} delay={t.q} color={mint.onBg} />
			</Sequence>
			<Sequence from={t.guess} durationInFrames={f(p.clips.guess.ms) + 14}>
				<PlayerBubble clip={p.clips.guess} />
			</Sequence>
			<Sequence from={t.no} durationInFrames={t.shot - t.no}>
				<Caption clip={p.clips.no} color={mint.onBg} size={170} top={300} />
			</Sequence>
			<Sequence from={t.why} durationInFrames={t.end - t.why}>
				<div style={{position: 'absolute', top: 225, left: 40, right: 40, height: 330, borderRadius: 48, background: '#FFFFFF'}} />
				<Caption clip={p.clips.why} color={INK} size={76} top={262} />
			</Sequence>
			<AbsoluteFill style={{background: '#FFFFFF', opacity: flash}} />
			{Object.entries({q: t.q, guess: t.guess, no: t.no, a: t.a, why: t.why}).map(([k, at]) => (
				<Sequence key={k} from={at}>
					<Audio src={staticFile(p.clips[k].src)} />
				</Sequence>
			))}
			{flashes.map((at) => (
				<Sequence key={at} from={at}>
					<Audio src={staticFile(p.sfx.flash)} volume={0.55} />
				</Sequence>
			))}
			<Sequence from={t.guess - 2}>
				<Audio src={staticFile(p.sfx.pop)} volume={0.4} />
			</Sequence>
			<Sequence from={t.end}>
				<Audio src={staticFile(p.sfx.win)} volume={0.35} />
			</Sequence>
		</AbsoluteFill>
	);
};
