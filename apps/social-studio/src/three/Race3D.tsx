// A or B as a race: the question over two contestants, the monkey counts down, they fly, the numbers climb.
import React from 'react';
import {AbsoluteFill, Audio, Easing, interpolate, Sequence, staticFile, useCurrentFrame} from 'remotion';
import {FONT, INK, SURF, tintFor} from '../theme';
import {blinkAt, Caption, EndText, f, mouthAt, pop, ramp, Shuttle, TennisBall} from './kit';
import {Monkey3D, type Vec3} from './Monkey3D';
import {Stage} from './Stage';
import type {SceneProps} from './types';

const yellow = tintFor('sports');
const FLY = 74;
const STEP = 24;
/** What the approved question says; the real top figures are 565 and about 263 km/h. */
const SPEED = {ball: 260, shuttle: 500};
const LEN = 74;

const lay = (p: SceneProps) => {
	const q = 5;
	const count = q + f(p.clips.q.ms) + 4;
	const fly = count + STEP * 3;
	const a = fly + FLY;
	const why = a + f(p.clips.a.ms) + 4;
	const end = why + f(p.clips.why.ms) + 14;
	return {q, count, fly, a, why, end, total: end + 56};
};
export const raceFrames = (p: SceneProps) => lay(p).total;

/** Distance flown, 0..1 of the track: the ball jumps ahead, the shuttle takes it back past half way. */
const ballAt = (k: number) => 0.86 * Easing.out(Easing.quad)(Math.min(1, k * 1.02));
const shuttleAt = (k: number) => Easing.bezier(0.42, 0.08, 0.5, 1)(k);

const Start: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	const t = lay(p);
	const w = (i: number) => t.q + f(p.clips.q.words[i].startMs);
	const hop = (at: number) => {
		const x = frame - at;
		return x < 0 || x > 40 ? 0 : Math.abs(Math.sin((x / 40) * Math.PI * 2)) * 1.0 * (1 - x / 40);
	};
	const armed = pop(frame, t.count - 4, 12);
	const n = Math.floor((frame - t.count) / STEP);
	const beat = frame >= t.count ? (frame - t.count) % STEP : 99;
	const bump = beat < 10 ? Math.sin((beat / 10) * Math.PI) : 0;
	const shake = frame > t.count + STEP * 2 ? (frame % 2 ? 1 : -1) * 0.035 : 0;
	// Each contestant drops in from above, one after the other, so frame 1 already moves.
	const inB = Math.min(1, pop(frame + 7, 0, 10));
	const inS = Math.min(1.05, pop(frame + 1, 0, 10));
	const on = (i: number) => 1 + 0.16 * (ramp(frame, w(i), w(i) + 5) - ramp(frame, w(i) + 26, w(i) + 34));
	return (
		<Stage camera={[0, 0.1, 19]} lookAt={[0, -1.1, 0]} fov={36}>
			<Monkey3D
				position={[0, -0.75, -1.6]}
				scale={1.12}
				pose={{
					mouth: mouthAt(frame, [{clip: p.clips.q, at: t.q}]) + (n >= 0 && beat < 8 ? 0.6 * Math.sin((beat / 8) * Math.PI) : 0),
					gazeX: -0.85 * (ramp(frame, w(7), w(7) + 4) - ramp(frame, w(9), w(9) + 4)) + 0.85 * (ramp(frame, w(10), w(10) + 4) - ramp(frame, t.count - 8, t.count - 4)),
					yaw: -0.28 * (ramp(frame, w(7), w(7) + 6) - ramp(frame, w(9), w(9) + 6)) + 0.28 * (ramp(frame, w(10), w(10) + 6) - ramp(frame, t.count - 8, t.count - 2)),
					brow: 0.3 + 0.5 * bump,
					eyeOpen: blinkAt(frame, [w(3), w(6), t.count - 6]),
					squash: 1 + 0.035 * bump,
					roll: 0.03 * Math.sin(frame * 0.1),
					rightHand: [1.55 + 0.25 * armed, -2.95 + 3.0 * armed - 0.35 * bump, 0.95],
					leftHand: [-1.55, -2.95, 0.95],
				}}
			/>
			<TennisBall position={[-1.72 + shake, -3.75 + hop(w(7)) + (1 - inB) * 3, 2.6]} spin={[0.5, frame * 0.02 - 0.4, 0.3]} scale={0.86 * on(7)} />
			<Shuttle position={[1.72 - shake, -3.72 + hop(w(10)) + (1 - inS) * 3, 2.6]} spin={[0.22, frame * 0.02, -0.12]} scale={0.72 * on(10)} />
		</Stage>
	);
};

const Track: React.FC = () => (
	<group>
		{[-2.6, 0, 2.6].map((x) => (
			<mesh key={x} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.01, -LEN / 2]}>
				<planeGeometry args={[0.16, LEN + 30]} />
				<meshBasicMaterial color="#FFFFFF" />
			</mesh>
		))}
		{Array.from({length: 24}, (_, i) => (
			<React.Fragment key={i}>
				{[-1.3, 1.3].map((x) => (
					<mesh key={x} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.01, -i * 4]}>
						<planeGeometry args={[1.5, 0.22]} />
						<meshBasicMaterial color={yellow.deep} />
					</mesh>
				))}
			</React.Fragment>
		))}
		{/* The finish: two rows of squares. */}
		{Array.from({length: 20}, (_, i) => (
			<mesh key={i} rotation={[-Math.PI / 2, 0, 0]} position={[-2.34 + (i % 10) * 0.52, 0.02, -LEN + 6 - Math.floor(i / 10) * 0.52]}>
				<planeGeometry args={[0.52, 0.52]} />
				<meshBasicMaterial color={(i + Math.floor(i / 10)) % 2 ? '#FFFFFF' : INK} />
			</mesh>
		))}
	</group>
);

const Streaks: React.FC<{at: Vec3; power: number}> = ({at, power}) => (
	<group position={at}>
		{Array.from({length: 7}, (_, i) => {
			const a = (i / 7) * Math.PI * 2;
			return (
				<mesh key={i} position={[Math.cos(a) * 0.75, Math.sin(a) * 0.75, 1.5 + power * (1.6 + (i % 3) * 0.7)]} rotation={[Math.PI / 2, 0, 0]}>
					<cylinderGeometry args={[0.012, 0.045, power * (3 + (i % 3) * 1.4) + 0.01, 8]} />
					<meshBasicMaterial color="#FFFFFF" transparent opacity={0.9 * power} />
				</mesh>
			);
		})}
	</group>
);

const Flight: React.FC = () => {
	const frame = useCurrentFrame();
	const k = Math.min(1, frame / (FLY - 8));
	const [b, s] = [ballAt(k) * (LEN - 2), shuttleAt(k) * (LEN - 2)];
	const lead = Math.max(b, s) * 0.36 + Math.min(b, s) * 0.64;
	const speed = (x: (k: number) => number) => (x(Math.min(1, k + 0.02)) - x(Math.max(0, k - 0.02))) * 14;
	const rattle = Math.sin(frame * 2.3) * 0.05 * Math.min(1, speed(shuttleAt));
	return (
		<Stage camera={[rattle, 5.4, -lead + 13.5]} lookAt={[0, 0.9, -lead - 5]} fov={42} floorY={null}>
			<Track />
			{/* A soft contact shadow each; the studio light's shadow box does not travel. */}
			{([[-1.3, b, 1.0], [1.3, s, 0.8]] as const).map(([x, d, r]) => (
				<mesh key={x} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.03, -d]}>
					<circleGeometry args={[r, 40]} />
					<meshBasicMaterial color={INK} transparent opacity={0.16} />
				</mesh>
			))}
			<TennisBall position={[-1.3, 1.5 + 0.08 * Math.sin(frame * 0.8), -b]} spin={[-frame * 0.55, 0, 0.3]} scale={0.95} />
			<Streaks at={[-1.3, 1.5, -b]} power={Math.min(1, speed(ballAt) * 0.7)} />
			<Shuttle position={[1.3, 1.5 + 0.08 * Math.cos(frame * 0.7), -s]} spin={[Math.PI / 2, frame * 0.4, 0]} scale={0.82} />
			<Streaks at={[1.3, 1.5, -s]} power={Math.min(1, speed(shuttleAt) * 0.9)} />
			<Monkey3D
				position={[0, 5.0, -LEN - 24]}
				scale={1.7}
				pose={{mouth: ramp(frame, 40, 52), eyeSize: 1 + 0.25 * ramp(frame, 40, 52), brow: 1, smile: 1.2, leftHand: [-1.9, 0.2 + 0.2 * Math.sin(frame * 0.6), 0.6], rightHand: [1.9, 0.2 - 0.2 * Math.sin(frame * 0.6), 0.6]}}
			/>
		</Stage>
	);
};

/** Clay columns to scale: 260 against 500. */
const Podium: React.FC<SceneProps> = (p) => {
	const t = lay(p);
	const frame = useCurrentFrame() + t.a;
	const w = (i: number) => t.why + f(p.clips.why.words[i].startMs);
	const full = 3.15;
	const hS = 0.4 + (full - 0.4) * ramp(frame, w(1), w(3) + 6, Easing.out(Easing.back(1.4)));
	const hB = 0.4 + (full * (SPEED.ball / SPEED.shuttle) - 0.4) * ramp(frame, w(7), w(10), Easing.out(Easing.back(1.4)));
	const cheer = 1 - ramp(frame, t.why - 4, t.why + 10);
	const base = -4.6;
	const bounce = Math.abs(Math.sin(frame * 0.3)) * cheer;
	return (
		<Stage camera={[0, 0.1, 19]} lookAt={[0, -1.1, 0]} fov={36} floorY={-4.6}>
			<Monkey3D
				position={[0, -0.95 + 0.35 * bounce, -1.8]}
				scale={0.92}
				pose={{
					mouth: mouthAt(frame, [{clip: p.clips.a, at: t.a}, {clip: p.clips.why, at: t.why}]),
					yaw: 0.32 * (ramp(frame, t.a, t.a + 5) - ramp(frame, w(6), w(6) + 7)) - 0.32 * ramp(frame, w(7), w(7) + 7),
					gazeX: 0.7 * (ramp(frame, t.a, t.a + 5) - ramp(frame, w(6), w(6) + 7)) - 0.7 * ramp(frame, w(7), w(7) + 7),
					brow: 0.7,
					eyeSize: 1 + 0.12 * cheer,
					eyeOpen: blinkAt(frame, [w(1), w(5), w(9)]),
					leftHand: [-1.55 - 0.3 * cheer, -2.95 + 3.1 * cheer, 0.95],
					rightHand: [1.55 + 0.3 * cheer, -2.95 + 3.1 * cheer, 0.95],
				}}
			/>
			{([[-1.95, hB, SURF], [1.95, hS, '#D42A72']] as const).map(([x, h, c]) => (
				<mesh key={x} position={[x, base + h / 2, 1.6]} castShadow receiveShadow>
					<cylinderGeometry args={[0.92, 0.92, h, 64]} />
					<meshPhysicalMaterial color={c} roughness={0.55} />
				</mesh>
			))}
			<TennisBall position={[-1.95, base + hB + 0.82, 1.6]} spin={[0.5, -0.4 + frame * 0.01, 0.3]} scale={0.82} />
			<Shuttle position={[1.95, base + hS + 1.02 + 0.5 * bounce, 1.6]} spin={[0.12, frame * 0.02, 0]} scale={0.72} />
		</Stage>
	);
};

const Chip: React.FC<{left: number; top: number; children: React.ReactNode; scale?: number; dark?: boolean}> = ({left, top, children, scale = 1, dark}) => (
	<div style={{position: 'absolute', left, top, transform: `translate(-50%,-50%) scale(${scale})`, background: dark ? INK : SURF, color: dark ? SURF : INK, borderRadius: 40, padding: '16px 34px', fontFamily: FONT, fontWeight: 800, fontSize: 54, letterSpacing: -1, whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums'}}>
		{children}
	</div>
);

const Outro: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	return (
		<>
			<Stage camera={[0, -0.6, 18.5]} lookAt={[0, 0.5, 0]} fov={36}>
				<Monkey3D position={[0, -1.7 - (1 - pop(frame, 0, 10)) * 2.5, 0]} scale={1.22} pose={{smile: 1.3, brow: 0.5, eyeOpen: blinkAt(frame, [24]), roll: 0.06, rightHand: [1.95 + 0.25 * Math.sin(frame * 0.42), -0.5, 0.9], leftHand: [-1.55, -2.95, 0.95]}} />
			</Stage>
			<EndText language={p.language} color={yellow.onBg} />
		</>
	);
};

export const Race3D: React.FC<SceneProps> = (p) => {
	const frame = useCurrentFrame();
	const t = lay(p);
	const n = Math.floor((frame - t.count) / STEP);
	const beat = (frame - t.count) % STEP;
	const fk = Math.min(1, Math.max(0, (frame - t.fly) / (FLY - 8)));
	const kmh = (top: number, at: number) => Math.round((top * interpolate(fk, [0, at], [0, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.quad)})) / 5) * 5;
	const w = (i: number) => t.why + f(p.clips.why.words[i].startMs);
	return (
		<AbsoluteFill style={{background: yellow.bg}}>
			<Sequence durationInFrames={t.fly}>
				<Start {...p} />
			</Sequence>
			<Sequence from={t.fly} durationInFrames={FLY}>
				<Flight />
			</Sequence>
			<Sequence from={t.a} durationInFrames={t.end - t.a}>
				<Podium {...p} />
			</Sequence>
			<Sequence from={t.end}>
				<Outro {...p} />
			</Sequence>

			<Sequence durationInFrames={t.count}>
				<Caption clip={p.clips.q} delay={t.q} color={INK} />
			</Sequence>
			{n >= 0 && n < 3 ? (
				<div style={{position: 'absolute', top: 210, left: 0, right: 0, textAlign: 'center', fontFamily: FONT, fontWeight: 800, fontSize: 340, lineHeight: 1, letterSpacing: -14, color: INK, transform: `scale(${1.25 - 0.25 * Math.min(1, beat / 5)})`}}>{3 - n}</div>
			) : null}
			{frame >= t.fly && frame < t.a ? (
				<>
					<Chip left={290} top={330}>{kmh(SPEED.ball, 0.4)} km/h</Chip>
					<Chip left={790} top={330} dark={fk > 0.62} scale={1 + 0.12 * ramp(frame, t.fly + FLY * 0.55, t.fly + FLY * 0.65)}>
						{kmh(SPEED.shuttle, 0.85)} km/h
					</Chip>
				</>
			) : null}
			<Sequence from={t.a} durationInFrames={t.why - t.a}>
				<Caption clip={p.clips.a} color={INK} size={130} lines={2} top={285} />
			</Sequence>
			<Sequence from={t.why} durationInFrames={t.end - t.why}>
				<Caption clip={p.clips.why} color={INK} size={68} lines={4} top={235} />
			</Sequence>

			{Object.entries({q: t.q, a: t.a, why: t.why}).map(([k, at]) => (
				<Sequence key={k} from={at}>
					<Audio src={staticFile(p.clips[k].src)} />
				</Sequence>
			))}
			{[0, 1, 2].map((i) => (
				<Sequence key={i} from={t.count + i * STEP}>
					<Audio src={staticFile(p.sfx.tick)} volume={0.5} />
				</Sequence>
			))}
			<Sequence from={t.fly}>
				<Audio src={staticFile(p.sfx.smash)} volume={0.7} />
			</Sequence>
			<Sequence from={t.fly + Math.round(FLY * 0.5)}>
				<Audio src={staticFile(p.sfx.whoosh)} volume={0.7} />
			</Sequence>
			{[w(1), w(7)].map((at) => (
				<Sequence key={at} from={at}>
					<Audio src={staticFile(p.sfx.pop)} volume={0.3} />
				</Sequence>
			))}
			<Sequence from={t.end}>
				<Audio src={staticFile(p.sfx.win)} volume={0.35} />
			</Sequence>
		</AbsoluteFill>
	);
};
