// The photo look of the "guess the sound" reel (founder's pick, 2026-12-29). Timeline and audio come from Sound.tsx.
// One flat red, one photo, one large text: the thing that plays the sound until the answer, then what made it.
import React from 'react';
import {AbsoluteFill, Easing, Img, cancelRender, continueRender, delayRender, interpolate, staticFile} from 'remotion';
import {COPY} from './copy';
import type {SoundItem, SoundSource} from './types';

type LookProps = {
	phase: 'hook' | 'question' | 'answer' | 'end';
	item: SoundItem;
	/** The first line on screen: the series name, or the opening line of a round; null: the question stands there from
	 * the first frame (most viewers left at 0:01, before they saw what is asked). */
	opening: string | null;
	copy: (typeof COPY)[keyof typeof COPY];
	source: SoundSource;
	/** "2/3" in a round. */
	of: string | null;
	/** Loudness now, 0 to 1. */
	level: number;
	listening: boolean;
	/** 0 to 1 through the sound. */
	heard: number;
	count: number | null;
	frame: number;
	/** Frames since the moment (negative before it). */
	since: {question: number; answer: number; why: number};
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

/** Text stays clear of the sides: a tall phone fills its height with the video and cuts up to about
 * 96 px off each side, and from SIDE.buttonsFrom down TikTok's buttons cover the right edge. Photos may bleed. */
const SIDE = {left: 150, right: 150, buttons: 230, buttonsFrom: 850};
const WIDE = 1080 - SIDE.left - SIDE.right;
const LOW_WIDE = 1080 - SIDE.left - SIDE.buttons;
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
const tie = (t: string) => t.replace(/(?<=^|\s)(\p{L},?|\d+)\s/gu, '$1\u00a0');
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
const LEADING = 0.93;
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
type Place = {h: number; left: number; top: number; /** The photo leaves the full width above it free: a wider, larger explanation. */ wideText?: boolean};
const PLACE: Record<string, Place> = {
	penguin: {h: 1640, left: 440, top: 640},
	jaguar: {h: 1330, left: 500, top: 960},
	cheetah: {h: 1420, left: 600, top: 670},
	hen: {h: 1060, left: -24, top: 960},
	nokia: {h: 1330, left: 590, top: 680},
	cricket: {h: 1230, left: 330, top: 720},
	tower: {h: 960, left: 225, top: 1030},
	train: {h: 1060, left: 120, top: 1190, wideText: true},
	modem: {h: 680, left: 50, top: 1110, wideText: true},
	geiger: {h: 640, left: 50, top: 1100, wideText: true},
	theremin: {h: 730, left: 60, top: 985, wideText: true},
	whale: {h: 1420, left: 580, top: 740},
	oboe: {h: 1640, left: 500, top: 660},
};

/** What plays the sound, where it stands and how it moves with the loudness; `cone`: only the middle of it moves. */
const SOURCE: Record<SoundSource, Place & {pump: number; sway: number; origin: string; cone: number}> = {
	speaker: {h: 1040, left: 310, top: 1130, pump: 0, sway: 0, origin: '50% 50%', cone: 0.11},
	gramophone: {h: 1040, left: 310, top: 1215, pump: 0.05, sway: -3, origin: '40% 60%', cone: 0},
};

export const PhotoLook: React.FC<LookProps> = (c) => {
	const photo = PLACE[c.item.art];
	const RED = '#FF4E2A';
	const type = (size: number, wght = 850, wdth = 62): React.CSSProperties => ({fontFamily: 'Archivo', fontSize: size, fontVariationSettings: `"wdth" ${wdth}, "wght" ${wght}`, lineHeight: 0.86, letterSpacing: '-0.012em', wordSpacing: '0.08em'});
	if (c.phase === 'answer' || c.phase === 'end') {
		const p = out(c.since.answer, 16);
		const end = c.phase === 'end';
		const name = fitHeadline(end ? 'Trubbo' : c.item.answer, WIDE, 420, 400);
		return (
			<AbsoluteFill style={{background: RED, color: INK}}>
				<div style={{...type(name.size), lineHeight: LEADING, position: 'absolute', left: SIDE.left - 4, top: 250, whiteSpace: 'nowrap', color: PAPER}}>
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
				<div style={{position: 'absolute', left: SIDE.left, top: 730, width: photo.wideText ? LOW_WIDE : 410}}>
					{end ? (
						<>
							<div style={{...type(64, 720, 72), lineHeight: 1, textWrap: 'balance'}}>{c.copy.tagline}</div>
							<div style={{...type(48, 560, 72), lineHeight: 1.1, marginTop: 26, whiteSpace: 'nowrap'}}>{c.copy.soon}</div>
						</>
					) : (
						<div style={{opacity: out(c.since.why, 8), transform: `translateY(${(1 - out(c.since.why)) * 24}px)`}}>
							<div style={{...type(photo.wideText ? 60 : c.item.explanation.length > 100 ? 47 : 54, 560, 78), lineHeight: 1.13, letterSpacing: 0, wordSpacing: 0, textWrap: 'pretty', whiteSpace: 'pre-line'}}>{tie(c.item.explanation)}</div>
							{c.item.credit ? <div style={{...type(30, 480, 74), lineHeight: 1.2, letterSpacing: 0, wordSpacing: 0, marginTop: 28}}>{c.item.credit}</div> : null}
						</div>
					)}
				</div>
			</AbsoluteFill>
		);
	}
	// Until the answer only the thing the sound comes out of: a photo of the animal would give it away.
	const hook = c.phase === 'hook';
	const opening = hook ? c.opening : null;
	const head = fitHeadline(opening ?? c.item.question, WIDE, opening ? 640 : 500, opening ? 400 : 300);
	const src = SOURCE[c.source];
	const p = out(c.frame + 6, 16);
	const bars = c.item.clip.bars;
	return (
		<AbsoluteFill style={{background: RED, color: PAPER, overflow: 'hidden'}}>
			<Img
				src={staticFile(`looks/${c.source}-cut.png`)}
				style={{position: 'absolute', height: src.h, left: src.left, top: src.top + (1 - p) * 500, transform: `rotate(${src.sway * c.level}deg) scale(${1 + c.level * src.pump})`, transformOrigin: src.origin}}
			/>
			{src.cone ? (
				<Img src={staticFile(`looks/${c.source}-cut.png`)} style={{position: 'absolute', height: src.h, left: src.left, top: src.top + (1 - p) * 500, clipPath: 'circle(36% at 47% 48%)', transform: `scale(${1 + c.level * src.cone})`, transformOrigin: '47% 48%'}} />
			) : null}
			{opening ? null : (
				<div style={{...type(92, 760, 75), position: 'absolute', left: SIDE.left, top: 235, lineHeight: 1, color: INK, whiteSpace: 'nowrap'}}>
					{c.copy.sound.title} {c.of}
				</div>
			)}
			<div style={{...type(head.size), lineHeight: LEADING, position: 'absolute', left: SIDE.left - 4, top: opening ? 250 : 365, whiteSpace: 'nowrap'}}>
				{head.lines.map((l) => (
					<div key={l}>
						<Big text={l} />
					</div>
				))}
			</div>
			{c.count ? (
				<div style={{...type(520), position: 'absolute', left: SIDE.left - 8, top: 930, lineHeight: 0.8}}>{c.count}</div>
			) : c.listening || hook ? (
				<div style={{position: 'absolute', left: SIDE.left, top: opening ? 930 : hook ? 950 : 1090, display: 'flex', alignItems: 'center', gap: 24}}>
					<Speaker size={62} color={PAPER} level={c.level} />
					<div style={{...type(76, 760, 75), lineHeight: 1}}>{hook ? c.copy.sound.on : c.heard >= 1 ? c.copy.sound.guess : c.copy.sound.listen}</div>
				</div>
			) : null}
			{c.listening && !c.count ? (
				<svg width={1080} height={150} style={{position: 'absolute', top: 910, left: 0}}>
					{Array.from({length: 90}, (_, i) => {
						// Only what has been heard: the shape of the rest can give the answer away.
						const v = i / 90 < c.heard ? (bars[Math.floor((((i / 90) * c.item.clip.plays) % 1) * bars.length)] ?? 0) : 0;
						const bh = Math.max(5, v * 146);
						return <rect key={i} x={SIDE.left + i * (LOW_WIDE / 90)} y={75 - bh / 2} width={5.5} height={bh} fill={PAPER} opacity={i / 90 < c.heard ? 1 : 0.34} />;
					})}
				</svg>
			) : null}
		</AbsoluteFill>
	);
};
