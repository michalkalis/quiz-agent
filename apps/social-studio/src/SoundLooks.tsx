// Two art directions for the "guess the sound" reel, for the founder to compare (2026-12-29). Timeline and audio come
// from Sound.tsx. Shared idea: a real photo or real letters carry the picture, one thing at a time, and nothing decorates.
import React from 'react';
import {AbsoluteFill, Easing, Img, cancelRender, continueRender, delayRender, interpolate, staticFile} from 'remotion';
import bearings from './anybodyBearings.json';
import type {SoundItem} from './types';

export type LookCtx = {
	phase: 'hook' | 'question' | 'answer' | 'end';
	item: SoundItem;
	hook: string;
	on: string;
	listen: string;
	guess: string;
	tagline: string;
	soon: string;
	/** Loudness now, or some frames ago. */
	level: (ago: number) => number;
	listening: boolean;
	/** 0 to 1 through the sound. */
	heard: number;
	count: number | null;
	frame: number;
	/** Frames since the moment (negative before it). */
	since: {question: number; listen: number; answer: number; why: number; end: number};
};
export type LookName = 'cover' | 'type';

export const loadLookFonts = () => {
	if (typeof document === 'undefined') return;
	const handle = delayRender('look fonts');
	const faces = ['Archivo', 'Anybody'].flatMap((name) =>
		[
			['latin', 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122'],
			['latin-ext', 'U+0100-02BA,U+1E00-1E9F'],
		].map(([sub, unicodeRange]) => new FontFace(name, `url(${staticFile(`fonts/${name}-${sub}.woff2`)}) format("woff2")`, {weight: '100 1000', stretch: '25% 151%', unicodeRange})),
	);
	Promise.all(faces.map((f) => f.load()))
		.then((all) => {
			all.forEach((f) => (document.fonts as unknown as Set<FontFace>).add(f));
			continueRender(handle);
		})
		.catch((e) => cancelRender(e));
};

const INK = '#14110F';
const PAPER = '#F5F1EA';
/** Fast start, long soft landing: things arrive, they do not bounce. */
const out = (frames: number, over = 14) => interpolate(frames, [0, over], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.bezier(0.16, 1, 0.3, 1)});
const Speaker: React.FC<{size: number; color: string; level: number}> = ({size, color, level}) => (
	<svg viewBox="0 0 46 40" width={(size * 46) / 40} height={size} style={{flexShrink: 0, display: 'block'}}>
		<path d="M3 14 H11 L22 4 V36 L11 26 H3 Z" fill={color} />
		<path d="M28 13 a9.5 9.5 0 0 1 0 14" fill="none" stroke={color} strokeWidth={4} opacity={level > 0.08 ? 1 : 0.3} />
		<path d="M34 6.5 a19 19 0 0 1 0 27" fill="none" stroke={color} strokeWidth={4} opacity={level > 0.35 ? 1 : 0.3} />
	</svg>
);

/* ---------- measuring variable type ---------- */

const cache = new Map<string, number>();
/** One-letter words never end a line (Slovak and Czech typesetting). */
const tie = (t: string) => t.replace(/(?<=^|\s)(\p{L})\s/gu, '$1\u00a0');
const measure = (family: string, text: string, wdth: number, wght: number) => {
	const key = `${family}|${text}|${wdth}|${wght}`;
	const hit = cache.get(key);
	if (hit) return hit;
	const el = document.createElement('span');
	el.style.cssText = `position:absolute;visibility:hidden;white-space:pre;font:100px ${family};font-kerning:normal;font-variation-settings:"wdth" ${wdth},"wght" ${wght}`;
	el.textContent = text;
	document.body.appendChild(el);
	const w = el.getBoundingClientRect().width;
	el.remove();
	if (document.fonts.check(`100px ${family}`, text)) cache.set(key, w);
	return w;
};
/** The width setting at which `text` in this size is `width` wide; `squeeze` is what the font cannot do itself. */
const widthFor = (family: string, text: string, size: number, width: number, wght: number, lo: number, hi: number) => {
	const want = (width / size) * 100;
	let a = lo;
	let b = hi;
	for (let i = 0; i < 7; i++) {
		const m = (a + b) / 2;
		if (measure(family, text, m, wght) < want) a = m;
		else b = m;
	}
	const wdth = Math.round(((a + b) / 2) * 4) / 4;
	return {wdth, squeeze: want / measure(family, text, wdth, wght)};
};

/** Where each photo sits: `h`, `left`, `top` of the cut-out, and the crops from the hook (texture only) through 3, 2, 1. */
type Place = {h: number; left: number; top: number};
const PHOTOS: Record<string, {cover: Place; type: Place; crops: Array<{z: number; x: number; y: number}>}> = {
	penguin: {
		cover: {h: 1640, left: 440, top: 640},
		type: {h: 1600, left: 24, top: 672},
		crops: [{z: 4.3, x: 0.3, y: 0.42}, {z: 3.6, x: 0.32, y: 0.52}, {z: 3, x: 0.35, y: 0.57}, {z: 2.5, x: 0.37, y: 0.6}],
	},
	jaguar: {
		cover: {h: 1330, left: 462, top: 690},
		type: {h: 1370, left: 34, top: 676},
		crops: [{z: 4.3, x: 0.46, y: 0.2}, {z: 3.7, x: 0.46, y: 0.2}, {z: 3.1, x: 0.47, y: 0.22}, {z: 2.5, x: 0.47, y: 0.25}],
	},
};

/* ---------- 1. cover: a real animal, one flat colour, big condensed letters ---------- */

const Cover: React.FC<{c: LookCtx}> = ({c}) => {
	const photo = PHOTOS[c.item.art];
	const RED = '#FF4E2A';
	const type = (size: number, wght = 850, wdth = 62): React.CSSProperties => ({fontFamily: 'Archivo', fontSize: size, fontVariationSettings: `"wdth" ${wdth}, "wght" ${wght}`, lineHeight: 0.86, letterSpacing: '-0.012em', wordSpacing: '0.08em'});
	if (c.phase === 'answer' || c.phase === 'end') {
		const p = out(c.since.answer, 16);
		const answerSize = Math.min(470, (985 / measure('Archivo', c.item.answer, 62, 850)) * 100);
		const end = c.phase === 'end';
		return (
			<AbsoluteFill style={{background: RED, color: INK}}>
				<div style={{...type(answerSize), position: 'absolute', left: 44, top: 250, width: 1000, whiteSpace: 'nowrap', color: PAPER}}>{end ? 'Trubbo' : c.item.answer}</div>
				<Img
					src={staticFile(`looks/${c.item.art}-cut.png`)}
					style={{position: 'absolute', height: photo.cover.h, left: photo.cover.left + (1 - p) * 90, top: photo.cover.top + (1 - p) * 900, transform: `rotate(${(1 - p) * 7}deg) scale(${1 + Math.max(0, c.since.answer) * 0.00025})`, transformOrigin: '50% 0%'}}
				/>
				<div style={{position: 'absolute', left: 48, top: 730, width: 400}}>
					{end ? (
						<>
							<div style={{...type(72, 720, 74), lineHeight: 1}}>{c.tagline}</div>
							<div style={{...type(42, 520, 82), lineHeight: 1.15, marginTop: 34, whiteSpace: 'nowrap'}}>{c.soon}</div>
						</>
					) : (
						<div style={{opacity: out(c.since.why, 8), transform: `translateY(${(1 - out(c.since.why)) * 24}px)`}}>
							<div style={{...type(46, 560, 80), lineHeight: 1.15, letterSpacing: 0, wordSpacing: 0, textWrap: 'pretty'}}>{tie(c.item.explanation)}</div>
							{c.item.credit ? <div style={{...type(30, 480, 74), lineHeight: 1.2, letterSpacing: 0, wordSpacing: 0, marginTop: 28}}>{c.item.credit}</div> : null}
						</div>
					)}
				</div>
			</AbsoluteFill>
		);
	}
	// So close that the photo is only a texture; every second of the countdown cuts one step back.
	const step = photo.crops[c.count ? 4 - c.count : 0];
	const z = step.z * (1 + c.level(0) * 0.03 + Math.max(0, c.since.question) * 0.00022);
	const w = 1280 * z;
	const h = 1920 * z;
	const bars = c.item.clip.bars;
	return (
		<AbsoluteFill style={{background: RED, color: PAPER, overflow: 'hidden'}}>
			<Img src={staticFile(`looks/${c.item.art}-bw.jpg`)} style={{position: 'absolute', width: w, height: h, maxWidth: 'none', left: 540 - w * step.x, top: 960 - h * step.y, mixBlendMode: 'multiply'}} />
			<AbsoluteFill style={{background: INK, opacity: 0.26}} />
			{c.phase === 'hook' ? (
				<>
					<div style={{...type(400), position: 'absolute', left: 38, top: 262}}>
						{['Čo je', 'to za', 'zvuk?'].map((l) => (
							<div key={l}>{l}</div>
						))}
					</div>
				</>
			) : (
				<div style={{...type(124, 760), position: 'absolute', left: 48, top: 262, width: 980, lineHeight: 0.98, textWrap: 'balance'}}>{tie(c.item.question)}</div>
			)}
			{c.count ? (
				<div style={{...type(560), position: 'absolute', left: 40, top: 960, lineHeight: 0.8}}>{c.count}</div>
			) : c.phase === 'hook' || c.listening ? (
				<div style={{position: 'absolute', left: 48, top: 1325, display: 'flex', alignItems: 'center', gap: 24}}>
					<Speaker size={62} color={PAPER} level={c.level(0)} />
					<div style={{...type(76, 760, 75), lineHeight: 1}}>{c.phase === 'hook' ? c.on : c.listen}</div>
				</div>
			) : null}
			{c.listening && !c.count ? (
				<svg width={1080} height={300} style={{position: 'absolute', top: 1000, left: 0}}>
					{Array.from({length: 90}, (_, i) => {
						const v = bars[Math.floor(((i / 90) * c.item.clip.plays % 1) * bars.length)] ?? 0;
						const bh = Math.max(5, v * 280);
						return <rect key={i} x={48 + i * 10.96} y={150 - bh / 2} width={7} height={bh} fill={PAPER} opacity={i / 90 < c.heard ? 1 : 0.34} />;
					})}
				</svg>
			) : null}
		</AbsoluteFill>
	);
};

/* ---------- 2. type: letters are the sound; the font itself gets wider and taller, nothing is stretched ---------- */

const CAP = 0.72;
/** One line that fills `width` and is `height` tall (capital letters). */
/** Air on the left and right of a glyph at weight 900, in em, at widths 50, 100 and 150 (read from the font file). */
const bearing = (ch: string, side: 0 | 1, wdth: number) => {
	const t = (bearings as Record<string, number[][]>)[ch];
	if (!t) return 0;
	const k = wdth < 100 ? 0 : 1;
	const p = (wdth - 50 - k * 50) / 50;
	return t[k][side] + (t[k + 1][side] - t[k][side]) * p;
};
const Fill: React.FC<{text: string; x: number; y: number; width: number; height: number; color: string}> = ({text, x, y, width, height, color}) => {
	const size = height / CAP;
	// The outer edges of the ink, not of the glyph boxes, meet the margins.
	const {wdth: rough} = widthFor('Anybody', text, size, width, 900, 50, 150);
	const air = (w: number) => (bearing(text[0], 0, w) + bearing(text[text.length - 1], 1, w)) * size;
	const {wdth} = widthFor('Anybody', text, size, width + air(rough), 900, 50, 150);
	const squeeze = width / ((measure('Anybody', text, wdth, 900) * size) / 100 - air(wdth));
	const left = x - bearing(text[0], 0, wdth) * size * squeeze;
	return (
		<svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}} width={1080} height={1920}>
			<text x={0} y={0} transform={`translate(${left} ${y + height}) scale(${squeeze} 1)`} fontSize={size} fill={color} style={{fontFamily: 'Anybody', fontVariationSettings: `"wdth" ${wdth}, "wght" 900`, whiteSpace: 'pre'}}>
				{text}
			</text>
		</svg>
	);
};
const Type: React.FC<{c: LookCtx}> = ({c}) => {
	const BG = '#F6E500';
	const X = 40;
	const W = 1000;
	const text = (size: number, wght = 720, wdth = 78): React.CSSProperties => ({fontFamily: 'Anybody', fontSize: size, fontVariationSettings: `"wdth" ${wdth}, "wght" ${wght}`, lineHeight: 1.13, letterSpacing: '-0.01em', wordSpacing: '0.06em'});
	/** Slow loudness: quick to rise, slow to fall, so letters breathe instead of shaking. */
	const swell = (ago: number) => {
		let sum = 0;
		for (let d = 0; d < 5; d++) sum += c.level(ago + d);
		return sum / 5;
	};
	/** Rows share a fixed height; the sound runs through them from the bottom up. */
	const rows = (lines: string[], top: number, height: number, gap: number, gain: number) => {
		const weight = lines.map((_, i) => 1 + gain * swell((lines.length - 1 - i) * 4));
		const sum = weight.reduce((a, b) => a + b, 0);
		let y = top;
		return lines.map((l, i) => {
			const h = ((height - gap * (lines.length - 1)) * weight[i]) / sum;
			const row = <Fill key={l} text={l} x={X} y={y} width={W} height={h} color={INK} />;
			y += h + gap;
			return row;
		});
	};
	/** One word whose letters push each other aside. */
	const word = (w: string, top: number, height: number, color: string, gain: number) => {
		const letters = [...w];
		const base = letters.map((l) => measure('Anybody', l, 80, 900));
		const share = letters.map((_, i) => base[i] * (1 + gain * swell(i)));
		const sum = share.reduce((a, b) => a + b, 0);
		const GAP = 9;
		let x = X;
		return letters.map((l, i) => {
			const width = (share[i] / sum) * (W - GAP * (letters.length - 1));
			const el = <Fill key={i} text={l} x={x} y={top} width={width} height={height} color={color} />;
			x += width + GAP;
			return el;
		});
	};
	if (c.phase === 'answer' || c.phase === 'end') {
		const p = out(c.since.answer, 14);
		const end = c.phase === 'end';
		return (
			<AbsoluteFill style={{background: BG, color: INK, overflow: 'hidden'}}>
				<Fill text={(end ? 'Trubbo' : c.item.answer).toLocaleUpperCase('sk')} x={X} y={300} width={W} height={180 + 150 * p} color={INK} />
				<Img src={staticFile(`looks/${c.item.art}-cut.png`)} style={{position: 'absolute', height: PHOTOS[c.item.art].type.h, left: PHOTOS[c.item.art].type.left - (1 - p) * 60, top: PHOTOS[c.item.art].type.top + (1 - p) * 900, filter: 'grayscale(1) contrast(1.12)', transformOrigin: '50% 0%', transform: `rotate(${-(1 - p) * 6}deg) scale(${1 + Math.max(0, c.since.answer) * 0.00025})`}} />
				<div style={{position: 'absolute', left: 690, top: 722, width: 352, opacity: end ? 1 : out(c.since.why, 8)}}>
					{end ? (
						<>
							<div style={text(60, 800, 70)}>{c.tagline}</div>
							<div style={{...text(36, 560, 80), marginTop: 28}}>{c.soon}</div>
						</>
					) : (
						<>
							<div style={{...text(43, 620, 72), lineHeight: 1.16, textWrap: 'pretty'}}>{tie(c.item.explanation)}</div>
							{c.item.credit ? <div style={{...text(28, 520, 70), lineHeight: 1.2, marginTop: 26}}>{c.item.credit}</div> : null}
						</>
					)}
				</div>
			</AbsoluteFill>
		);
	}
	return (
		<AbsoluteFill style={{background: BG, color: INK, overflow: 'hidden'}}>
			{c.phase === 'hook' ? (
				rows(['ČO JE', 'TO ZA', 'ZVUK?'], 320, 960, 34, 2.6)
			) : (
				<div style={{...text(104, 800, 66), position: 'absolute', left: X, top: 262, width: 990, textWrap: 'balance'}}>{tie(c.item.question)}</div>
			)}
			{c.phase === 'question' && !c.listening ? <Fill text="?" x={X} y={850} width={300 + 700 * out(c.since.question, 14)} height={430} color={INK} /> : null}
			{c.phase === 'question' && c.count ? <Fill text={String(c.count)} x={X} y={850} width={W} height={430} color={INK} /> : null}
			{c.phase === 'question' && c.listening && !c.count ? word(c.listen.toLocaleUpperCase('sk'), 850, 430, INK, 2.6) : null}
			{c.phase === 'hook' ? (
				<div style={{position: 'absolute', left: X + 4, top: 1335, display: 'flex', alignItems: 'center', gap: 22}}>
					<Speaker size={62} color={INK} level={c.level(0)} />
					<div style={text(66, 800, 78)}>{c.on}</div>
				</div>
			) : null}
			
		</AbsoluteFill>
	);
};

export const LOOKS: Record<LookName, React.FC<{c: LookCtx}>> = {cover: Cover, type: Type};
