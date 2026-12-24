// Draws one picture of the pose library per frame; rendered only by `npm run host`.
import React, {useLayoutEffect, useRef} from 'react';
import {useCurrentFrame} from 'remotion';
import {PLUSH_FRAG} from './plushShader';
import {LIBRARY} from './poses';

export const HOST_PX = 880;
const VERT = `#version 300 es
void main(){vec2 v=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(v*2.-1.,0,1);}`;

function draw(canvas: HTMLCanvasElement, index: number) {
	const g = canvas.getContext('webgl2', {premultipliedAlpha: true, preserveDrawingBuffer: true, alpha: true});
	if (!g) throw new Error('no WebGL2');
	const shader = (type: number, src: string) => {
		const s = g.createShader(type)!;
		g.shaderSource(s, src);
		g.compileShader(s);
		if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(s) ?? 'shader');
		return s;
	};
	const p = g.createProgram()!;
	g.attachShader(p, shader(g.VERTEX_SHADER, VERT));
	g.attachShader(p, shader(g.FRAGMENT_SHADER, PLUSH_FRAG));
	g.linkProgram(p);
	if (!g.getProgramParameter(p, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(p) ?? 'link');
	g.useProgram(p);
	const u = (n: string) => g.getUniformLocation(p, n);
	const {pose} = LIBRARY[index];
	g.viewport(0, 0, HOST_PX, HOST_PX);
	g.uniform2f(u('R'), HOST_PX, HOST_PX);
	g.uniform1i(u('P'), pose.joy ? 1 : 0);
	g.uniform1f(u('Z'), 0.92);
	g.uniform1f(u('M'), pose.mouth);
	g.uniform1f(u('B'), pose.lid);
	g.uniform2f(u('G'), ...pose.gaze);
	g.uniform2f(u('HD'), ...pose.head);
	g.uniform3fv(u('A'), pose.arms.flat());
	g.clearColor(0, 0, 0, 0);
	g.clear(g.COLOR_BUFFER_BIT);
	// Small tiles keep one GPU job short.
	g.enable(g.SCISSOR_TEST);
	const n = 12;
	const t = Math.ceil(HOST_PX / n);
	for (let i = 0; i < n * n; i++) {
		g.scissor((i % n) * t, Math.floor(i / n) * t, t, t);
		g.drawArrays(g.TRIANGLES, 0, 3);
		g.finish();
	}
}

export const PlushSheet: React.FC = () => {
	const frame = useCurrentFrame();
	const ref = useRef<HTMLCanvasElement>(null);
	useLayoutEffect(() => draw(ref.current!, frame), [frame]);
	return <canvas key={frame} ref={ref} width={HOST_PX} height={HOST_PX} />;
};
