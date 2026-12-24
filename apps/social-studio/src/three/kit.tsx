// Shared pieces of the 3D scenes: word captions, the mouth driven by the voice, text on 3D boards, props.
import React, {useEffect, useMemo, useState} from 'react';
import {continueRender, delayRender, Easing, interpolate, spring, useCurrentFrame} from 'remotion';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import {COPY} from '../copy';
import {fitWhy} from '../fitWhy';
import {FONT, INK, SURF} from '../theme';
import type {Language} from '../types';
import {Ball, Fur, type Vec3} from './Monkey3D';
import type {SceneClip} from './types';

export const FPS = 30;
export const f = (ms: number) => Math.round((ms / 1000) * FPS);

/** 0..1 ease between two frames. */
export const ramp = (frame: number, from: number, to: number, ease = Easing.inOut(Easing.cubic)) =>
	interpolate(frame, [from, to], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease});
export const pop = (frame: number, at: number, damping = 11) => (frame < at ? 0 : spring({frame: frame - at, fps: FPS, config: {damping, stiffness: 170, mass: 0.7}}));

/** Mouth opening at `frame` for clips laid at given start frames (two-frame smoothing, so it chews rather than flickers). */
export const mouthAt = (frame: number, laid: {clip: SceneClip; at: number}[]) => {
	for (const {clip, at} of laid) {
		const i = frame - at;
		if (i >= 0 && i < clip.levels.length) return 0.5 * (clip.levels[i] ?? 0) + 0.3 * (clip.levels[i - 1] ?? 0) + 0.2 * (clip.levels[i + 1] ?? 0);
	}
	return 0;
};
/** A blink of ~0.2 s at each given frame. */
export const blinkAt = (frame: number, at: number[], len = 6) => {
	const hit = at.find((a) => frame >= a && frame < a + len);
	return hit === undefined ? 1 : Math.abs(Math.cos((Math.PI * (frame - hit + 0.5)) / len));
};

/** visual-style.md rule 34: one band, bold, words turn solid as they are spoken. */
export const Caption: React.FC<{clip: SceneClip; color: string; size?: number; lines?: number; top?: number; /** frames the line stands before the voice starts */ delay?: number}> = ({clip, color, size = 88, lines = 3, top = 265, delay = 0}) => {
	const ms = ((useCurrentFrame() - delay) / FPS) * 1000;
	const text = clip.words.map((w) => w.text).join(' ');
	const fit = fitWhy(text, {width: 900, maxLines: lines, size, minSize: 50, weight: 800}).size;
	return (
		<div style={{position: 'absolute', top, left: 70, right: 70, textAlign: 'center', fontFamily: FONT, fontWeight: 800, fontSize: fit, lineHeight: 1.08, letterSpacing: -1.5, color, textWrap: 'balance'}}>
			{clip.words.map((w, i) => (
				<React.Fragment key={i}>
					<span style={{opacity: interpolate(ms, [w.startMs - 60, w.startMs + 60], [0.28, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>{w.text}</span>{' '}
				</React.Fragment>
			))}
		</div>
	);
};

/** What the player says: the white bubble near the bottom (rule 34). */
export const PlayerBubble: React.FC<{clip: SceneClip}> = ({clip}) => {
	const frame = useCurrentFrame();
	const p = pop(frame, 0, 13);
	return (
		<div style={{position: 'absolute', bottom: 420, left: 0, right: 0, display: 'flex', justifyContent: 'center', transform: `translateY(${(1 - p) * 60}px) scale(${0.8 + 0.2 * p})`, opacity: Math.min(1, p * 2)}}>
			<div style={{background: SURF, color: INK, borderRadius: 60, padding: '30px 56px', fontFamily: FONT, fontWeight: 700, fontSize: 68, letterSpacing: -1}}>
				{clip.words.map((w, i) => (
					<span key={i} style={{opacity: (frame / FPS) * 1000 >= w.startMs - 40 ? 1 : 0}}>
						{w.text}{' '}
					</span>
				))}
			</div>
		</div>
	);
};

export const EndText: React.FC<{language: Language; color: string}> = ({language, color}) => {
	const p = pop(useCurrentFrame(), 2, 14);
	const c = COPY[language];
	return (
		<div style={{position: 'absolute', top: 270, left: 0, right: 0, textAlign: 'center', fontFamily: FONT, color, transform: `translateY(${(1 - p) * 40}px)`, opacity: Math.min(1, p * 2)}}>
			<div style={{fontSize: 170, fontWeight: 800, letterSpacing: -6, lineHeight: 1}}>Trubbo</div>
			<div style={{fontSize: 62, fontWeight: 700, marginTop: 24}}>{c.tagline}</div>
			<div style={{fontSize: 46, fontWeight: 600, marginTop: 14}}>{c.soon}</div>
		</div>
	);
};

/** A canvas drawn once the brand font is in, as a texture. */
export const useCanvasTexture = (w: number, h: number, draw: (c: CanvasRenderingContext2D) => void, key: string) => {
	const advance = useThree((s) => s.advance);
	const [tex, setTex] = useState<THREE.CanvasTexture | null>(null);
	const [handle] = useState(() => delayRender(`texture ${key}`));
	useEffect(() => {
		document.fonts.load(`800 100px "Rethink Sans"`).then(() => {
			const el = document.createElement('canvas');
			[el.width, el.height] = [w, h];
			draw(el.getContext('2d')!);
			const t = new THREE.CanvasTexture(el);
			t.colorSpace = THREE.SRGBColorSpace;
			t.anisotropy = 8;
			setTex(t);
		});
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [key]);
	// Draw the scene again with the texture in it before the frame is captured.
	useEffect(() => {
		if (!tex) return;
		advance(performance.now());
		continueRender(handle);
	}, [tex, advance, handle]);
	return tex;
};

export const TennisBall: React.FC<{position: Vec3; spin?: Vec3; scale?: number}> = ({position, spin = [0, 0, 0], scale = 1}) => {
	const seam = useMemo(() => {
		// The classic tennis ball curve on a unit sphere.
		const [a, b] = [0.44, 0.0];
		const pts = Array.from({length: 121}, (_, i) => {
			const t = (i / 120) * Math.PI * 2;
			const v = new THREE.Vector3((1 - a) * Math.sin(t) + a * Math.sin(3 * t), (1 - a) * Math.cos(t) - a * Math.cos(3 * t) + b, 2 * Math.sqrt(a * (1 - a)) * Math.cos(2 * t));
			return v.normalize().multiplyScalar(0.985);
		});
		return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, true), 240, 0.045, 10, true);
	}, []);
	return (
		<group position={position} rotation={spin} scale={scale}>
			<mesh castShadow receiveShadow>
				<sphereGeometry args={[1, 64, 48]} />
				<meshPhysicalMaterial color="#B9DB1F" roughness={0.95} sheen={1} sheenRoughness={0.4} sheenColor="#E9FF7A" />
			</mesh>
			<mesh geometry={seam} castShadow>
				<meshStandardMaterial color="#FFFFFF" roughness={0.7} />
			</mesh>
		</group>
	);
};

/** Cork down (-y), feathers up. */
export const Shuttle: React.FC<{position: Vec3; spin?: Vec3; scale?: number}> = ({position, spin = [0, 0, 0], scale = 1}) => {
	const feather = useMemo(() => {
		const s = new THREE.Shape();
		s.moveTo(-0.04, 0);
		s.lineTo(-0.05, 0.75);
		s.bezierCurveTo(-0.3, 0.95, -0.3, 1.75, -0.02, 2.0);
		s.bezierCurveTo(0.28, 1.8, 0.3, 0.95, 0.05, 0.75);
		s.lineTo(0.04, 0);
		return new THREE.ExtrudeGeometry(s, {depth: 0.03, bevelEnabled: true, bevelSize: 0.015, bevelThickness: 0.015, bevelSegments: 2, curveSegments: 16});
	}, []);
	return (
		<group position={position} rotation={spin} scale={scale}>
			<mesh position={[0, -0.95, 0]} castShadow receiveShadow>
				<sphereGeometry args={[0.52, 40, 30, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2]} />
				<meshStandardMaterial color="#F4E3C3" roughness={0.75} />
			</mesh>
			<mesh position={[0, -0.8, 0]} castShadow>
				<cylinderGeometry args={[0.52, 0.52, 0.3, 40]} />
				<meshStandardMaterial color="#D42A72" roughness={0.5} />
			</mesh>
			{Array.from({length: 14}, (_, i) => (
				<group key={i} rotation={[0, (i / 14) * Math.PI * 2, 0]}>
					<mesh geometry={feather} position={[0, -0.7, 0.4]} rotation={[0.42, 0.18, 0]} castShadow receiveShadow>
						<meshStandardMaterial color="#FFFFFF" roughness={0.8} side={THREE.DoubleSide} />
					</mesh>
				</group>
			))}
			{[0.05, 0.4].map((y, i) => (
				<mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]}>
					<torusGeometry args={[0.74 + i * 0.16, 0.022, 8, 60]} />
					<meshStandardMaterial color="#C9CCD6" />
				</mesh>
			))}
		</group>
	);
};

const KFUR = new THREE.MeshPhysicalMaterial({color: '#8E97A6', roughness: 0.8, sheen: 0.3, sheenRoughness: 0.5, sheenColor: new THREE.Color('#D5DCE8')});
const KPALE = new THREE.MeshPhysicalMaterial({color: '#E9ECF2', roughness: 0.85});
export const Koala: React.FC<{position: Vec3; yaw: number; scale?: number; blink?: number; children?: React.ReactNode}> = ({position, yaw, scale = 1, blink = 1, children}) => (
	<group position={position} rotation={[0, yaw, 0]} scale={scale}>
		<Ball p={[0, -2.75, -0.1]} s={[1.15, 1.28, 0.95]} color="#8E97A6" />
		<Fur c={[0, -2.75, -0.1]} s={[1.15, 1.28, 0.95]} n={620} size={0.125} mat={KFUR} skip={(x, y, z) => z > 0.4 && (x / 0.66) ** 2 + ((y + 0.12) / 0.74) ** 2 < 1} />
		<Ball p={[0, -2.9, 0.2]} s={[0.8, 0.98, 0.78]} color="#E9ECF2" />
		<Ball p={[0, 0, 0]} s={[1.28, 1.15, 1.0]} color="#8E97A6" />
		<Fur c={[0, 0, 0]} s={[1.28, 1.15, 1.0]} n={900} size={0.112} mat={KFUR} skip={(x, y, z) => z > 0.45 && (x / 0.72) ** 2 + ((y + 0.12) / 0.74) ** 2 < 1} />
		<Ball p={[0, -0.12, 0.42]} s={[0.94, 0.86, 0.72]} color="#A7AFBD" />
		{[-1, 1].map((s) => (
			<group key={s}>
				<Fur c={[s * 1.4, 0.72, -0.1]} s={[0.6, 0.6, 0.3]} n={230} size={0.13} mat={KFUR} />
				<Fur c={[s * 1.4, 0.68, 0.16]} s={[0.34, 0.34, 0.12]} n={70} size={0.12} mat={KPALE} />
				<group position={[s * 0.52, 0.2, 1.0]} scale={[1, blink, 1]}>
					<mesh scale={[0.13, 0.13, 0.09]}>
						<sphereGeometry args={[1, 32, 24]} />
						<meshPhysicalMaterial color="#1B1512" roughness={0.12} clearcoat={1} />
					</mesh>
					<mesh position={[0.045, 0.05, 0.08]} scale={0.036}>
						<sphereGeometry args={[1, 16, 12]} />
						<meshBasicMaterial color="#FFFFFF" />
					</mesh>
				</group>
			</group>
		))}
		<Ball p={[0, -0.12, 1.12]} s={[0.29, 0.44, 0.26]} color="#23262E" rough={0.35} />
		<Ball p={[0, -0.68, 0.98]} s={[0.42, 0.2, 0.18]} color="#E9ECF2" />
		<Ball p={[0, -0.7, 1.15]} s={[0.17, 0.022, 0.02]} color="#3F4350" />
		{children}
	</group>
);
