// Pose library of the plush mascot: every picture the videos need, drawn once by `npm run host`
// (about 300 pictures) and played back at HOST_FPS, so a video renders as fast as before.
export const HOST_FPS = 15;
type V3 = [number, number, number];
export type Pose = {
	/** Closed happy eyes. */
	joy: boolean;
	/** 0 = the closed smile, 1 = wide open. */
	mouth: number;
	/** 1 = eyes open. */
	lid: number;
	gaze: [number, number];
	/** Head tilt (radians) and lift. */
	head: [number, number];
	/** Left elbow, left hand, right elbow, right hand. */
	arms: [V3, V3, V3, V3];
};

const REST: Pose['arms'] = [[-1.72, -0.68, 0.1], [-1.42, -1.74, 0.32], [1.72, -0.68, 0.1], [1.42, -1.74, 0.32]];
const UP: Pose['arms'] = [[-2.1, -0.3, 0.1], [-1.72, 1.2, 0.15], [2.1, -0.3, 0.1], [1.72, 1.2, 0.15]];
const CHIN: Pose['arms'] = [[-1.72, -0.68, 0.1], [-1.42, -1.74, 0.32], [1.78, -1.3, 0.95], [0.36, -0.5, 1.3]];

const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const mixArms = (a: Pose['arms'], b: Pose['arms'], t: number) => a.map((p, i) => p.map((v, k) => mix(v, b[i][k], t)) as V3) as Pose['arms'];
const move = (arms: Pose['arms'], d: [V3, V3, V3, V3]) => arms.map((p, i) => p.map((v, k) => v + d[i][k]) as V3) as Pose['arms'];
const ease = (t: number) => t * t * (3 - 2 * t);
const wave = (i: number, n: number, times = 1, phase = 0) => Math.sin(((i * times) / n + phase) * Math.PI * 2);

/** Loops are this many pictures long (3.2 s). */
export const LOOP = 48;
export const JOY_LOOP = 10;
export const MOVE = 5;
/** Mouth openings drawn for speech. */
export const MOUTHS = [0, 0.3, 0.55, 0.8];

const talk = (i: number, m: number): Pose => ({
	joy: false,
	mouth: MOUTHS[m],
	lid: i === 30 || i === 32 ? 0.45 : i === 31 ? 0.05 : 1,
	gaze: [0.012 * wave(i, LOOP), 0],
	head: [0.045 * wave(i, LOOP), 0.022 * wave(i, LOOP, 2) + 0.02 * MOUTHS[m]],
	arms: move(REST, [[0, 0.03 * wave(i, LOOP, 2), 0], [0.07 * wave(i, LOOP), 0.08 * wave(i, LOOP, 2, 0.1), 0.05], [0, 0.03 * wave(i, LOOP, 2), 0], [0.07 * wave(i, LOOP), 0.08 * wave(i, LOOP, 2, 0.6), 0.05]]),
});
const think = (i: number): Pose => ({
	joy: false,
	mouth: 0,
	lid: i === 22 || i === 24 ? 0.45 : i === 23 ? 0.05 : 1,
	gaze: [0.05 * wave(i, LOOP), 0.05],
	head: [-0.09 + 0.035 * wave(i, LOOP), 0.01 * wave(i, LOOP, 2)],
	arms: move(CHIN, [[0, 0, 0], [0, 0.03 * wave(i, LOOP), 0], [0, 0, 0], [0.03 * wave(i, LOOP, 2), 0.02 * wave(i, LOOP, 4), 0]]),
});
const joy = (i: number): Pose => ({
	joy: true,
	mouth: 1,
	lid: 1,
	gaze: [0, 0],
	head: [0.07 * wave(i, JOY_LOOP), 0.05 * Math.abs(wave(i, JOY_LOOP))],
	arms: move(UP, [[0, 0, 0], [0.12 * wave(i, JOY_LOOP), 0.12 * wave(i, JOY_LOOP), 0], [0, 0, 0], [0.12 * wave(i, JOY_LOOP), -0.12 * wave(i, JOY_LOOP), 0]]),
});
const between = (a: Pose, b: Pose, i: number): Pose => {
	const t = ease((i + 1) / (MOVE + 1));
	return {
		joy: t > 0.5 ? b.joy : a.joy,
		mouth: mix(a.mouth, b.mouth, t),
		lid: 1,
		gaze: [mix(a.gaze[0], b.gaze[0], t), mix(a.gaze[1], b.gaze[1], t)],
		head: [mix(a.head[0], b.head[0], t), mix(a.head[1], b.head[1], t)],
		arms: mixArms(a.arms, b.arms, t),
	};
};

/** Every picture in order, with its name (`talk-<mouth>-<i>`, `think-<i>`, `joy-<i>`, `<from>2<to>-<i>`). */
export const LIBRARY: {name: string; pose: Pose}[] = [
	...MOUTHS.flatMap((_, m) => Array.from({length: LOOP}, (_, i) => ({name: `talk-${m}-${i}`, pose: talk(i, m)}))),
	...Array.from({length: LOOP}, (_, i) => ({name: `think-${i}`, pose: think(i)})),
	...Array.from({length: JOY_LOOP}, (_, i) => ({name: `joy-${i}`, pose: joy(i)})),
	...Array.from({length: MOVE}, (_, i) => ({name: `joy2talk-${i}`, pose: between(joy(0), talk(0, 0), i)})),
	...Array.from({length: MOVE}, (_, i) => ({name: `talk2think-${i}`, pose: between(talk(0, 0), think(0), i)})),
	...Array.from({length: MOVE}, (_, i) => ({name: `think2joy-${i}`, pose: between(think(0), joy(0), i)})),
];

/** The opening screen with the host cheering (also the cover). */
export const HOST_COVER_MS = 400;
