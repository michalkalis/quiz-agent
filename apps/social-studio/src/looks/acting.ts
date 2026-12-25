// What the mascot does during one question, as a dry quiz host: it looks at you, barely moves, and reacts late.
import {roundTimeline} from '../timing';
import type {RoundItem} from '../types';

export type LookName = 'podcast' | 'bar' | 'text';
export const LOOK_FPS = 15;
type V3 = [number, number, number];
export type DryPose = {lid: [number, number]; brow: [number, number]; gaze: [number, number]; head: [number, number]; mouth: number; arms: [V3, V3, V3, V3]};

/** Pictures of the mascot per look: the full frame's camera plus the part that is drawn. */
export const FRAMING: Record<LookName, {zoom: number; cam: [number, number]; x: number; y: number; w: number; h: number; /** Moved down on screen by this much. */ drop?: number}> = {
	// x, y = top left of the drawn part in the 1080 × 1920 frame
	podcast: {zoom: 0.74, cam: [1.45, 1.2], x: 0, y: 740, w: 1080, h: 960},
	bar: {zoom: 0.66, cam: [2.3, 1.2], x: 0, y: 760, w: 1080, h: 860},
	text: {zoom: 0.74, cam: [1.3, 1.2], x: 0, y: 740, w: 1080, h: 800, drop: 60},
};

/** The mascot is drawn at this share of its size on screen. */
export const DRAWN = 0.75;

type Key = {at: number; lid?: [number, number]; brow?: [number, number]; gaze?: [number, number]; head?: [number, number]; ms?: number};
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
	const flat: [number, number] = [0.36, 0.36];
	const keys: Key[] = [
		{at: -1000, lid: flat, brow: [0, 0], gaze: [0, 0], head: [0, 0]},
		{at: 1500, head: [0.05, 0]},
		{at: 2100, brow: [0, 0.07], lid: [0.36, 0.22]},
		{at: 3500, brow: [0, 0], lid: flat, head: [-0.03, 0]},
		// The wait: stares, looks away, looks back, one brow up.
		{at: cd + 250, head: [0, 0], lid: [0.42, 0.42]},
		{at: cd + 1300, gaze: [0.052, 0.012], ms: 160},
		{at: cd + 2350, gaze: [0, 0], ms: 160},
		{at: cd + 2900, brow: [-0.01, 0.1], lid: [0.44, 0.16], head: [0.09, 0], ms: 260},
		// The answer: a small nod, then back to business.
		{at: rv + 120, brow: [0.05, 0.05], lid: [0.22, 0.22], head: [0, -0.06], ms: 200},
		{at: rv + 520, head: [0, 0.01], ms: 260},
		{at: why, brow: [0, 0], lid: flat, head: [-0.05, 0]},
		{at: why + 2600, head: [0.05, 0], brow: [0.06, 0]},
		{at: why + 3600, brow: [0, 0]},
		{at: why + 5600, head: [-0.02, 0]},
		{at: end - 600, gaze: [-0.052, 0.01], lid: [0.4, 0.4], ms: 180},
		{at: end + 300, gaze: [0, 0], brow: [0, 0.09], lid: [0.4, 0.18], head: [0.07, 0], ms: 220},
	];
	const at = (key: 'lid' | 'brow' | 'gaze' | 'head'): [number, number] => {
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
	// Slow, heavy blinks.
	const blinkAt = [900, 4300, cd + 700, cd + 2150, why + 1200, why + 4600, end + 1300];
	const blink = Math.max(0, ...blinkAt.map((b) => 1 - Math.abs(ms - b) / 170));
	const lid = at('lid').map((l) => l + (0.93 - l) * Math.min(1, blink * 1.5)) as [number, number];
	const head = at('head');
	const s = ms / 1000;
	const breath = Math.sin(s * 1.5);
	return {
		lid,
		brow: at('brow'),
		gaze: at('gaze'),
		head: [head[0] + 0.012 * Math.sin(s * 0.9), head[1] + 0.008 * breath + 0.012 * loud],
		mouth: loud < 0.1 ? 0 : 0.14 + 0.5 * Math.min(1, loud),
		arms: (look === 'text' ? GRIP : REST).map((p, i) => [p[0], p[1] + (i % 2 ? 0 : 0.012 * breath), p[2]]) as DryPose['arms'],
	};
}
