// Draws the pictures of a look: `mascot` one per frame, `set` the room (behind or in front). See cli/look.ts.
import React, {useLayoutEffect, useRef} from 'react';
import {useCurrentFrame} from 'remotion';
import type {RoundItem} from '../types';
import {DRAWN, FRAMING, LOOK_FPS, dryPose, type LookName} from './acting';
import {DRY_FRAG} from './dryShader';
import {SET_FRAG} from './sets';

export type LookSheetProps = {look: LookName; part: 'mascot' | 'back' | 'front'; item: RoundItem};
const VERT = `#version 300 es
void main(){vec2 v=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(v*2.-1.,0,1);}`;
const norm = (v: number[]) => v.map((x) => x / Math.hypot(...v));

/** Key light, its colour, fill, rim direction and rim colour, and how dark the shadow on the ground is. */
const LIGHT: Record<LookName, {ld: number[]; kc: number[]; ac: number[]; rd: number[]; rc: number[]; gs: number}> = {
	podcast: {ld: [-0.75, 0.6, 0.62], kc: [0.86, 0.75, 0.62], ac: [0.2, 0.22, 0.3], rd: [0.9, 0.35, -0.35], rc: [0.3, 0.5, 0.85], gs: 0},
	bar: {ld: [-0.35, 0.95, 0.7], kc: [0.78, 0.63, 0.48], ac: [0.25, 0.21, 0.21], rd: [0.95, -0.05, -0.1], rc: [1.0, 0.45, 0.14], gs: 0.75},
	text: {ld: [0.3, 0.95, 0.85], kc: [0.72, 0.72, 0.72], ac: [0.66, 0.68, 0.72], rd: [0, 1, 0], rc: [0, 0, 0], gs: 0},
};

export const LookSheet: React.FC<LookSheetProps> = ({look, part, item}) => {
	const frame = useCurrentFrame();
	const ref = useRef<HTMLCanvasElement>(null);
	const program = useRef<WebGLProgram | null>(null);
	const cam = FRAMING[look];
	const W = part === 'mascot' ? cam.w * DRAWN : 1080;
	const H = part === 'mascot' ? cam.h * DRAWN : 1920;
	useLayoutEffect(() => {
		const g = ref.current!.getContext('webgl2', {premultipliedAlpha: true, preserveDrawingBuffer: true, alpha: true});
		if (!g) throw new Error('no WebGL2');
		const shader = (type: number, src: string) => {
			const s = g.createShader(type)!;
			g.shaderSource(s, src);
			g.compileShader(s);
			if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(s) ?? 'shader');
			return s;
		};
		// Compiled once per tab: that takes longer than a picture.
		if (!program.current) {
			const made = g.createProgram()!;
			g.attachShader(made, shader(g.VERTEX_SHADER, VERT));
			g.attachShader(made, shader(g.FRAGMENT_SHADER, part === 'mascot' ? DRY_FRAG : SET_FRAG));
			g.linkProgram(made);
			if (!g.getProgramParameter(made, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(made) ?? 'link');
			program.current = made;
		}
		const p = program.current;
		g.useProgram(p);
		const u = (n: string) => g.getUniformLocation(p, n);
		g.viewport(0, 0, W, H);
		const k = part === 'mascot' ? DRAWN : 1;
		g.uniform2f(u('F'), 1080 * k, 1920 * k);
		g.uniform2f(u('CAM'), ...cam.cam);
		g.uniform1f(u('Z'), cam.zoom);
		if (part === 'mascot') {
			const pose = dryPose((frame / LOOK_FPS) * 1000, item, look);
			const l = LIGHT[look];
			g.uniform2f(u('R'), W, H);
			g.uniform2f(u('O'), cam.x * k, 1920 * k - cam.y * k - H);
			g.uniform1i(u('P'), 0);
			g.uniform1f(u('M'), pose.mouth);
			g.uniform2f(u('LID'), ...pose.lid);
			g.uniform1f(u('ES'), 1.2);
			g.uniform2f(u('BR'), ...pose.brow);
			g.uniform2f(u('G'), ...pose.gaze);
			g.uniform2f(u('HD'), ...pose.head);
			g.uniform1f(u('SM'), pose.smirk);
			g.uniform1f(u('BL'), 0.45);
			g.uniform1f(u('GS'), l.gs);
			g.uniform3fv(u('LD'), norm(l.ld));
			g.uniform3fv(u('KC'), l.kc);
			g.uniform3fv(u('AC'), l.ac);
			g.uniform3fv(u('RD'), norm(l.rd));
			g.uniform3fv(u('RC'), l.rc);
			g.uniform3fv(u('A'), pose.arms.flat());
		} else {
			g.uniform1i(u('S'), look === 'podcast' ? 0 : 1);
			g.uniform1i(u('L'), part === 'back' ? 0 : 1);
		}
		g.clearColor(0, 0, 0, 0);
		g.disable(g.SCISSOR_TEST);
		g.clear(g.COLOR_BUFFER_BIT);
		g.enable(g.SCISSOR_TEST);
		const n = 12;
		const tw = Math.ceil(W / n);
		const th = Math.ceil(H / n);
		for (let i = 0; i < n * n; i++) {
			g.scissor((i % n) * tw, Math.floor(i / n) * th, tw, th);
			g.drawArrays(g.TRIANGLES, 0, 3);
			g.finish();
		}
	}, [frame, look, part, item, W, H, cam]);
	return <canvas ref={ref} width={W} height={H} />;
};
