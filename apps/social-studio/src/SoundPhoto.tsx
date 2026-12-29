// The photo look of the "guess the sound" reel (founder's pick, 2026-12-29). Timeline and audio come from Sound.tsx.
// One flat red, one photo, one large text: a listening ear until the answer, then the real thing in colour.
import React from 'react';
import {AbsoluteFill, Easing, Img, cancelRender, continueRender, delayRender, interpolate, staticFile} from 'remotion';
import type {SoundItem} from './types';

export type LookCtx = {
	phase: 'hook' | 'question' | 'answer' | 'end';
	item: SoundItem;
	/** The first line on screen: the question, or the opening line of a round. */
	opening: string;
	on: string;
	listenLabel: string;
	/** After the sound, while there is no countdown. */
	guess: string;
	tagline: string;
	soon: string;
	/** Loudness now, or some frames ago. */
	level: (ago: number) => number;
	listening: boolean;
	/** Still the first sound: it asks to turn the sound on. */
	first: boolean;
	/** "2/3" in a round. */
	of: string | null;
	/** 0 to 1 through the sound. */
	heard: number;
	count: number | null;
	/** Frames since the moment (negative before it). */
	since: {question: number; listen: number; answer: number; why: number; end: number};
};

export const loadLookFonts = () => {
	if (typeof document === 'undefined') return;
	const handle = delayRender('look fonts');
	const faces = ['Archivo'].flatMap((name) =>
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
/** ľ, ď and ť run into a tall next letter at display size ("Koľko" read as "Kolko"), so they get a little room. */
export const Big: React.FC<{text: string}> = ({text}) => (
	<>
		{text.split(/([ľďť])(?=[bdfhkltíľ])/u).map((part, i) => (i % 2 ? <span key={i} style={{marginRight: '0.07em'}}>{part}</span> : part))}
	</>
);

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
/** One-letter words and numbers never end a line (Slovak and Czech typesetting). */
const tie = (t: string) => t.replace(/(?<=^|\s)(\p{L}|\d+)\s/gu, '$1\u00a0');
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
/** The line breaks that let a short text stand as large as possible in a box, and that size. */
const LEADING = 0.88;
const fitHeadline = (text: string, width: number, height: number, max: number) => {
	const words = tie(text).split(' ');
	const wide = (l: string) => measure('Archivo', l, 62, 850) - l.length * 1.2 + (l.match(/\s/g)?.length ?? 0) * 8 + (l.match(/[ľďť](?=[bdfhkltíľ])/gu)?.length ?? 0) * 7;
	const all = Array.from({length: 2 ** (words.length - 1)}, (_, cut) => {
		const lines = [words[0]];
		words.slice(1).forEach((w, i) => ((cut >> i) & 1 ? lines.push(w) : (lines[lines.length - 1] += ` ${w}`)));
		const widths = lines.map(wide);
		return {lines, size: Math.min(max, (width / Math.max(...widths)) * 100, height / (lines.length * LEADING)), even: Math.min(...widths) / Math.max(...widths)};
	});
	// Nearly as large but with more even lines looks better than one word alone on a line.
	const top = Math.max(...all.map((o) => o.size));
	const best = all.filter((o) => o.size >= top * 0.86).reduce((a, b) => (b.even > a.even ? b : a));
	return best;
};

/** Where the cut-out of each answer stands: its height and top left corner. */
const PLACE: Record<string, {h: number; left: number; top: number}> = {
	penguin: {h: 1640, left: 440, top: 640},
	jaguar: {h: 1330, left: 462, top: 690},
	cheetah: {h: 1420, left: 470, top: 640},
	hen: {h: 1060, left: -24, top: 960},
	nokia: {h: 1330, left: 500, top: 680},
	cricket: {h: 1230, left: 330, top: 720},
	tower: {h: 960, left: 225, top: 935},
	train: {h: 1060, left: 120, top: 1190},
};

export const PhotoLook: React.FC<{c: LookCtx}> = ({c}) => {
	const photo = PLACE[c.item.art];
	const RED = '#FF4E2A';
	const type = (size: number, wght = 850, wdth = 62): React.CSSProperties => ({fontFamily: 'Archivo', fontSize: size, fontVariationSettings: `"wdth" ${wdth}, "wght" ${wght}`, lineHeight: 0.86, letterSpacing: '-0.012em', wordSpacing: '0.08em'});
	if (c.phase === 'answer' || c.phase === 'end') {
		const p = out(c.since.answer, 16);
		const end = c.phase === 'end';
		const name = fitHeadline(end ? 'Trubbo' : c.item.answer, 985, 420, 400);
		return (
			<AbsoluteFill style={{background: RED, color: INK}}>
				<div style={{...type(name.size), lineHeight: LEADING, position: 'absolute', left: 44, top: 250, whiteSpace: 'nowrap', color: PAPER}}>
					{name.lines.map((l) => (
						<div key={l}>
							<Big text={l} />
						</div>
					))}
				</div>
				<Img
					src={staticFile(`looks/${c.item.art}-cut.png`)}
					style={{position: 'absolute', height: photo.h, left: photo.left + (1 - p) * 90, top: photo.top + (1 - p) * 900, transform: `rotate(${(1 - p) * 7}deg) scale(${1 + Math.max(0, c.since.answer) * 0.00025})`, transformOrigin: '50% 0%'}}
				/>
				<div style={{position: 'absolute', left: 48, top: 730, width: 420}}>
					{end ? (
						<>
							<div style={{...type(72, 720, 74), lineHeight: 1, textWrap: 'balance'}}>{c.tagline}</div>
							<div style={{...type(42, 520, 82), lineHeight: 1.15, marginTop: 34, whiteSpace: 'nowrap'}}>{c.soon}</div>
						</>
					) : (
						<div style={{opacity: out(c.since.why, 8), transform: `translateY(${(1 - out(c.since.why)) * 24}px)`}}>
							<div style={{...type(c.item.explanation.length > 100 ? 47 : 54, 560, 78), lineHeight: 1.13, letterSpacing: 0, wordSpacing: 0, textWrap: 'pretty', whiteSpace: 'pre-line'}}>{tie(c.item.explanation)}</div>
							{c.item.credit ? <div style={{...type(30, 480, 74), lineHeight: 1.2, letterSpacing: 0, wordSpacing: 0, marginTop: 28}}>{c.item.credit}</div> : null}
						</div>
					)}
				</div>
			</AbsoluteFill>
		);
	}
	// Until the answer there is only the listening ear: a photo of the animal would give it away.
	const text = c.phase === 'hook' ? c.opening : c.item.question;
	const head = fitHeadline(text, 984, c.of ? 520 : 610, 330);
	const z = 1 + c.level(0) * 0.02 + Math.max(0, c.since.question + 70) * 0.00035 + (c.count ? (4 - c.count) * 0.08 : 0);
	const bars = c.item.clip.bars;
	return (
		<AbsoluteFill style={{background: RED, color: PAPER, overflow: 'hidden'}}>
			<Img src={staticFile('looks/ear.jpg')} style={{position: 'absolute', left: 0, top: 190, width: 1080, height: 1920, transform: `scale(${z})`, transformOrigin: '100% 60%', mixBlendMode: 'multiply'}} />
			<div style={{...type(head.size), lineHeight: LEADING, position: 'absolute', left: 44, top: c.of ? 372 : 250, whiteSpace: 'nowrap'}}>
				{head.lines.map((l) => (
					<div key={l}>
						<Big text={l} />
					</div>
				))}
			</div>
			{c.of && c.phase !== 'hook' ? <div style={{...type(96, 760, 75), position: 'absolute', left: 48, top: 235, lineHeight: 1, color: INK}}>{c.of}</div> : null}
			{c.count ? (
				<div style={{...type(520), position: 'absolute', left: 40, top: 920, lineHeight: 0.8}}>{c.count}</div>
			) : c.listening || c.first ? (
				<div style={{position: 'absolute', left: 48, top: 1165, display: 'flex', alignItems: 'center', gap: 24}}>
					<Speaker size={62} color={PAPER} level={c.level(0)} />
					<div style={{...type(76, 760, 75), lineHeight: 1}}>{c.heard >= 1 ? c.guess : c.listening ? c.listenLabel : c.on}</div>
				</div>
			) : null}
			{c.listening && !c.count ? (
				<svg width={1080} height={180} style={{position: 'absolute', top: 1252, left: 0}}>
					{Array.from({length: 90}, (_, i) => {
						const v = bars[Math.floor((((i / 90) * c.item.clip.plays) % 1) * bars.length)] ?? 0;
						const bh = Math.max(5, v * 176);
						return <rect key={i} x={48 + i * 10.96} y={90 - bh / 2} width={7} height={bh} fill={PAPER} opacity={i / 90 < c.heard ? 1 : 0.34} />;
					})}
				</svg>
			) : null}
		</AbsoluteFill>
	);
};
