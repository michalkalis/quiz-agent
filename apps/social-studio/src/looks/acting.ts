// What the mascot does during one question, as a quiz host: wide awake, curious, a bit sly.
// The eyelids move only to blink: half-closed eyes read as "stoned" (founder 2026-12-25).
import {roundTimeline} from '../timing';
import type {RoundItem} from '../types';

export type LookName = 'podcast' | 'bar' | 'text';
export const LOOK_FPS = 15;
type V3 = [number, number, number];
export type DryPose = {lid: [number, number]; brow: [number, number]; gaze: [number, number]; head: [number, number]; mouth: number; /** 0 = even smile, 1 = one-sided. */ smirk: number; arms: [V3, V3, V3, V3]};

/** Pictures of the mascot per look: the full frame's camera plus the part that is drawn. */
export const FRAMING: Record<LookName, {zoom: number; cam: [number, number]; x: number; y: number; w: number; h: number; /** Moved down on screen by this much. */ drop?: number}> = {
	// x, y = top left of the drawn part in the 1080 × 1920 frame
	podcast: {zoom: 0.74, cam: [1.45, 1.2], x: 0, y: 740, w: 1080, h: 960},
	bar: {zoom: 0.66, cam: [2.3, 1.2], x: 0, y: 760, w: 1080, h: 860},
	text: {zoom: 0.74, cam: [1.3, 1.2], x: 0, y: 740, w: 1080, h: 800, drop: 60},
};

/** The mascot is drawn at this share of its size on screen. */
export const DRAWN = 0.75;

type Key = {at: number; brow?: [number, number]; gaze?: [number, number]; head?: [number, number]; smirk?: [number, number]; ms?: number};
const ease = (t: number) => t * t * (3 - 2 * t);
/** Hands on the edge the mascot looks over (the `text` look). */
export const EDGE_Y = 1452;
const GRIP: DryPose['arms'] = [[-1.7, -1.5, 0.2], [-1.38, -0.4, 0.95], [1.7, -1.5, 0.2], [1.38, -0.4, 0.95]];
const REST: DryPose['arms'] = [[-1.72, -0.68, 0.1], [-1.30, -1.78, 0.42], [1.72, -0.68, 0.1], [1.30, -1.78, 0.42]];

export const timelineOf = (it: RoundItem) => roundTimeline([it.questionMs], [{answerMs: it.answerMs, whyChars: it.q.explanation.length}], 0);

export function dryPose(ms: number, it: RoundItem, look: LookName): DryPose {
	const t = timelineOf(it);
	const cd = t.steps[0].cdStart;
	const rv = t.reveals[0].start;
	const why = t.reveals[0].whyStart;
	const end = t.endStart;
	const keys: Key[] = [
		// Asks: looks at you, brows up on the first words, a glance up at the question.
		{at: -1000, brow: [0.02, 0.05], gaze: [0, 0], head: [0.05, 0], smirk: [0.5, 0]},
		{at: 1100, brow: [0, 0], head: [-0.03, 0]},
		{at: 2000, gaze: [-0.012, 0.04], ms: 130},
		{at: 2800, gaze: [0, 0], brow: [0.03, 0.03], ms: 130},
		{at: 3600, brow: [0, 0], head: [0.04, 0]},
		// The wait: thinks along, looks back, one brow up: "so?"
		{at: cd + 200, gaze: [0.04, 0.03], head: [-0.07, 0.01], brow: [0.02, 0.02], ms: 180},
		{at: cd + 1500, gaze: [-0.04, 0.03], head: [-0.03, 0.01], ms: 180},
		{at: cd + 2600, gaze: [0, 0], brow: [-0.015, 0.055], head: [0.1, 0], smirk: [1, 0], ms: 240},
		// The answer: a quick nod and a wide, even smile.
		{at: rv + 60, brow: [0.05, 0.05], head: [0.02, -0.05], smirk: [0, 0], ms: 160},
		{at: rv + 320, head: [0, 0.025], ms: 220},
		{at: rv + 700, head: [0, 0], ms: 260},
		{at: why, brow: [0, 0], head: [-0.05, 0], smirk: [0.4, 0]},
		{at: why + 1900, gaze: [0.01, 0.04], ms: 130},
		{at: why + 2700, gaze: [0, 0], head: [0.05, 0], brow: [0.035, 0.035], ms: 200},
		{at: why + 3700, brow: [0, 0]},
		{at: why + 5400, head: [-0.03, 0], brow: [0.01, 0.045], smirk: [1, 0]},
		{at: end + 100, gaze: [0, 0], brow: [0.03, 0.03], head: [0.07, 0], smirk: [0.2, 0], ms: 260},
	];
	const at = (key: 'brow' | 'gaze' | 'head' | 'smirk'): [number, number] => {
		let v: [number, number] = [0, 0];
		for (const k of keys) {
			const to = k[key];
			if (!to || ms < k.at) continue;
			const p = ease(Math.min(1, (ms - k.at) / (k.ms ?? 420)));
			v = [v[0] + (to[0] - v[0]) * p, v[1] + (to[1] - v[1]) * p];
		}
		return v;
	};
	const level = (src: number[] | undefined, from: number) => {
		const i = ((ms - from) / 1000) * 30;
		return i < 0 || !src ? 0 : ((src[Math.floor(i)] ?? 0) + (src[Math.floor(i) + 1] ?? 0)) / 2;
	};
	const loud = Math.max(level(it.questionLevels, t.steps[0].voiceStart), level(it.answerLevels, t.reveals[0].voiceStart));
	// Quick, light blinks, some in pairs.
	const blinkAt = [1000, 2750, 4400, cd + 1450, cd + 2550, rv + 640, why + 1500, why + 1780, why + 4300, why + 6500, end + 1200];
	const blink = Math.max(0, ...blinkAt.map((b) => 1 - Math.abs(ms - b) / 115));
	const lid = 0.93 * Math.min(1, blink * 1.5);
	const head = at('head');
	const s = ms / 1000;
	const breath = Math.sin(s * 1.5);
	return {
		lid: [lid, lid],
		smirk: at('smirk')[0],
		brow: at('brow'),
		gaze: at('gaze'),
		head: [head[0] + 0.012 * Math.sin(s * 0.9), head[1] + 0.008 * breath + 0.02 * loud],
		mouth: loud < 0.1 ? 0 : 0.14 + 0.5 * Math.min(1, loud),
		arms: (look === 'text' ? GRIP : REST).map((p, i) => [p[0], p[1] + (i % 2 ? 0 : 0.012 * breath), p[2]]) as DryPose['arms'],
	};
}
