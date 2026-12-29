// Four other looks for the "guess the sound" reel, for the founder to compare (2026-12-29). Same timeline and audio as Sound.tsx.
import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import {fitWhy} from './fitWhy';
import {Monkey} from './Monkey';
import {SoundArt} from './SoundArt';
import {INK, SURF} from './theme';
import type {SoundItem} from './types';

export type LookCtx = {
	phase: 'hook' | 'question' | 'answer' | 'end';
	item: SoundItem;
	hook: string;
	title: [string, string];
	on: string;
	listen: string;
	guess: string;
	tagline: string;
	soon: string;
	/** Loudness now, or some frames ago. */
	level: (ago: number) => number;
	/** The sound runs in the question phase. */
	listening: boolean;
	/** 0 to 1 through the clip. */
	heard: number;
	/** 3, 2, 1 or null. */
	count: number | null;
	frame: number;
	/** Springs 0 to 1 since the moment. */
	since: {question: number; listen: number; answer: number; why: number; end: number};
};
export type LookName = 'photo' | 'night' | 'letters' | 'chat';

const L = 80;
const W = 920;
const Center: React.FC<{top: number; children: React.ReactNode; style?: React.CSSProperties}> = ({top, children, style}) => (
	<div style={{position: 'absolute', left: L, width: W, top, textAlign: 'center', ...style}}>{children}</div>
);
const Speaker: React.FC<{size: number; color: string; level: number}> = ({size, color, level}) => (
	<svg viewBox="0 0 48 40" width={(size * 48) / 40} height={size} style={{flexShrink: 0}}>
		<path d="M4 14 H11 L21 5 V35 L11 26 H4 Z" fill={color} stroke={color} strokeWidth={4} strokeLinejoin="round" />
		<path d="M29 13 a10 10 0 0 1 0 14" fill="none" stroke={color} strokeWidth={4.5} strokeLinecap="round" opacity={0.35 + 0.65 * Math.min(1, level * 2)} />
		<path d="M36 6 a20 20 0 0 1 0 28" fill="none" stroke={color} strokeWidth={4.5} strokeLinecap="round" opacity={0.35 + 0.65 * Math.min(1, level * 1.2)} />
	</svg>
);
const Bars: React.FC<{bars: number[]; heard: number; color: string; height: number; w?: number}> = ({bars, heard, color, height, w = 10}) => (
	<div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height, flex: 1}}>
		{bars.map((b, i) => (
			<div key={i} style={{width: w, borderRadius: w / 2, height: Math.max(w, b * height), background: color, opacity: i / bars.length < heard ? 1 : 0.35}} />
		))}
	</div>
);
const End: React.FC<{c: LookCtx; bg: string; fg: string}> = ({c, bg, fg}) => (
	<AbsoluteFill style={{background: bg, color: fg, alignItems: 'center', paddingTop: 480}}>
		<Monkey size={330} mood="happy" headphones />
		<div style={{fontSize: 170, fontWeight: 800, letterSpacing: '-0.03em', marginTop: 40}}>Trubbo</div>
		<div style={{fontSize: 60, fontWeight: 700}}>{c.tagline}</div>
		<div style={{fontSize: 46, fontWeight: 600, marginTop: 24}}>{c.soon}</div>
	</AbsoluteFill>
);

/** A real photo in coarse pixels that get finer with the countdown. */
const Photo: React.FC<{c: LookCtx}> = ({c}) => {
	if (c.phase === 'end') return <End c={c} bg="#2C45F5" fg={SURF} />;
	const open = c.phase === 'answer';
	const grid = open ? null : c.count === 1 ? '18x32' : c.count ? '13x23' : '9x16';
	const q = fitWhy(c.item.question, {width: W - 40, maxLines: 5, size: 70, minSize: 50, weight: 700}).size;
	const photoEnd = 'linear-gradient(180deg, rgba(8,9,14,0) 38%, rgba(8,9,14,.8) 56%, rgba(8,9,14,.94) 72%)';
	const shade = (a: number, b: number) => `linear-gradient(180deg, rgba(8,9,14,${a}) 0%, rgba(8,9,14,${a * 0.75}) 34%, rgba(8,9,14,0) 48%, rgba(8,9,14,0) 58%, rgba(8,9,14,${b}) 76%)`;
	return (
		<AbsoluteFill style={{background: INK, color: SURF}}>
			<Img src={staticFile(`looks/${c.item.art}${grid ? `-${grid}.png` : '.jpg'}`)} style={{position: 'absolute', width: 1080, height: 1920, imageRendering: grid ? 'pixelated' : 'auto', transform: `scale(${open ? 1.12 - 0.12 * c.since.answer : 1.02 + c.level(0) * 0.07})`}} />
			<AbsoluteFill style={{background: open ? photoEnd : shade(0.62, 0.1)}} />
			{c.phase === 'hook' ? (
				<>
					<Center top={235} style={{fontSize: 215, fontWeight: 800, lineHeight: 0.92, letterSpacing: '-0.03em'}}>{c.title.map((t) => <div key={t}>{t}</div>)}</Center>
					<Center top={690} style={{fontSize: 74, fontWeight: 700}}>{c.hook}</Center>
				</>
			) : null}
			{c.phase === 'question' ? <Center top={245} style={{fontSize: q, fontWeight: 700, lineHeight: 1.18, letterSpacing: -0.8, textWrap: 'balance', opacity: c.since.question}}>{c.item.question}</Center> : null}
			{!open ? (
				<div style={{position: 'absolute', left: 540 - 190, top: 960, width: 380, height: 380, borderRadius: 190, background: SURF, color: INK, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${1 + c.level(0) * 0.18})`, boxShadow: `0 0 0 ${20 + c.level(2) * 60}px rgba(255,255,255,.28)`}}>
					{c.count ? <div style={{fontSize: 270, fontWeight: 800}}>{c.count}</div> : <Speaker size={190} color={INK} level={c.level(0)} />}
				</div>
			) : null}
			{!open ? <Center top={1385} style={{fontSize: 62, fontWeight: 800, textShadow: '0 2px 24px rgba(0,0,0,.6)'}}>{c.phase === 'hook' ? c.on : c.listening ? (c.heard < 1 ? c.listen : c.guess) : ''}</Center> : null}
			{open ? (
				<div style={{position: 'absolute', left: L, width: W, bottom: 480}}>
					<div style={{fontSize: fitWhy(c.item.answer, {width: W, maxLines: 1, size: 190, minSize: 70, weight: 800}).size, fontWeight: 800, lineHeight: 1, letterSpacing: '-0.03em', transform: `translateY(${(1 - c.since.answer) * 60}px)`}}>{c.item.answer}</div>
					<div style={{fontSize: 50, fontWeight: 600, lineHeight: 1.25, marginTop: 24, opacity: c.since.why}}>{c.item.explanation}</div>
					{c.item.credit ? <div style={{fontSize: 24, marginTop: 18, opacity: c.since.why}}>{c.item.credit}</div> : null}
				</div>
			) : null}
		</AbsoluteFill>
	);
};

/** Dark and quiet: one ring drawn by the sound, small text, nothing else. */
const Night: React.FC<{c: LookCtx}> = ({c}) => {
	const BG = '#0D0F1A';
	const ACC = '#FFD23F';
	if (c.phase === 'end') return <End c={c} bg="#2C45F5" fg={SURF} />;
	const n = 96;
	const open = c.phase === 'answer';
	const cy = open ? 810 : 940;
	const q = fitWhy(c.item.question, {width: W, maxLines: 4, size: 64, minSize: 48, weight: 600}).size;
	return (
		<AbsoluteFill style={{background: BG, color: SURF}}>
			<svg width={1080} height={1920} style={{position: 'absolute'}}>
				{Array.from({length: n}, (_, i) => {
					const a = (i / n) * 2 * Math.PI - Math.PI / 2;
					const bar = c.item.clip.bars[Math.floor((Math.abs(((i * 2) % (2 * n)) - n) / n) * (c.item.clip.bars.length - 1))] ?? 0;
					const loud = c.level(Math.floor(Math.abs(i - n / 2) / 8));
					const r = 300;
					const h = 14 + (0.35 + 0.65 * bar) * loud * 130 + (Math.sin(i * 1.7) + 1) * loud * 26;
					const lit = c.phase === 'question' && c.listening ? i / n < c.heard : c.phase !== 'question';
					return <line key={i} x1={540 + r * Math.cos(a)} y1={cy + r * Math.sin(a)} x2={540 + (r + h) * Math.cos(a)} y2={cy + (r + h) * Math.sin(a)} stroke={lit ? ACC : '#5A6080'} strokeWidth={10} strokeLinecap="round" />;
				})}
				{open ? <circle cx={540} cy={cy} r={272 * c.since.answer} fill="#F4EFE8" /> : null}
			</svg>
			{open ? (
				<div style={{position: 'absolute', left: 540 - 235, top: cy - 147, transform: `scale(${c.since.answer * 1.55})`}}><SoundArt name={c.item.art} accent="#2C45F5" width={470} /></div>
			) : (
				<div style={{position: 'absolute', left: 0, right: 0, top: cy - 170, textAlign: 'center', fontSize: 270, lineHeight: '340px', fontWeight: 700, color: c.count ? ACC : SURF}}>{c.count ?? '?'}</div>
			)}
			{c.phase === 'hook' ? (
				<>
					<Center top={250} style={{fontSize: 150, fontWeight: 700, letterSpacing: '-0.025em'}}>{c.title.join(' ')}</Center>
					<Center top={440} style={{fontSize: 66, fontWeight: 500, color: '#B9BED6'}}>{c.hook}</Center>
				</>
			) : null}
			{c.phase === 'question' ? <Center top={270} style={{fontSize: q, fontWeight: 600, lineHeight: 1.25, textWrap: 'balance', opacity: c.since.question}}>{c.item.question}</Center> : null}
			{open ? <Center top={320} style={{fontSize: fitWhy(c.item.answer, {width: W, maxLines: 1, size: 150, minSize: 64, weight: 700}).size, fontWeight: 700, letterSpacing: '-0.025em', opacity: c.since.answer}}>{c.item.answer}</Center> : null}
			{open ? <Center top={1400} style={{fontSize: 46, fontWeight: 500, lineHeight: 1.28, color: '#D5D9EA', opacity: c.since.why, top: undefined, bottom: 470}}>{c.item.explanation}{c.item.credit ? <div style={{fontSize: 22, marginTop: 12}}>{c.item.credit}</div> : null}</Center> : null}
			{!open ? (
				<Center top={1400} style={{display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 22, fontSize: 52, fontWeight: 600, color: ACC}}>
					{c.phase === 'hook' || c.listening ? <Speaker size={50} color={ACC} level={c.level(0)} /> : null}
					{c.phase === 'hook' ? c.on : c.listening ? (c.heard < 1 ? c.listen : c.guess) : ''}
				</Center>
			) : null}
		</AbsoluteFill>
	);
};

/** Poster of huge letters that stretch with the sound. */
const Letters: React.FC<{c: LookCtx}> = ({c}) => {
	const PAPER = '#F4EFE8';
	const RED = '#FF4B2B';
	if (c.phase === 'end') return <End c={c} bg={RED} fg={INK} />;
	const row = (text: string, i: number, size: number, stretch: boolean) => (
		<div key={text + i} style={{display: 'flex', justifyContent: 'center', height: size * 0.98, alignItems: 'flex-end'}}>
			{[...text].map((ch, j) => {
				const v = stretch ? c.level(((j * 3 + i * 2) % 7) + 0) * (0.35 + 0.65 * Math.abs(Math.sin(j * 2.1 + i * 1.3 + Math.floor(c.frame / 3)))) : 0;
				return <span key={j} style={{display: 'inline-block', whiteSpace: 'pre', fontSize: size, lineHeight: 1, fontWeight: 800, letterSpacing: '-0.03em', transformOrigin: '50% 82%', transform: `scaleY(${1 + v * 0.55})`}}>{ch}</span>;
			})}
		</div>
	);
	const fit = (t: string, max: number) => fitWhy(t, {width: W, maxLines: 1, size: max, minSize: 80, weight: 800}).size;
	if (c.phase === 'answer')
		return (
			<AbsoluteFill style={{background: RED, color: INK}}>
				<Center top={245}>{row(c.item.answer, 0, fit(c.item.answer, 300), false)}</Center>
				<div style={{position: 'absolute', left: 540 - 460, width: 920, top: 520, transform: `translateY(${(1 - c.since.answer) * 200}px) scale(${0.6 + 0.4 * c.since.answer})`}}><div style={{width: 600, height: 600, borderRadius: 300, background: PAPER, display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto'}}><SoundArt name={c.item.art} accent={INK} width={740} /></div></div>
				<div style={{position: 'absolute', left: L, width: W, top: 1160, fontSize: 52, fontWeight: 700, lineHeight: 1.2, opacity: c.since.why}}>{c.item.explanation}{c.item.credit ? <div style={{fontSize: 24, fontWeight: 500, marginTop: 14}}>{c.item.credit}</div> : null}</div>
			</AbsoluteFill>
		);
	const words = c.phase === 'hook' ? c.title : c.listening && !c.count ? [c.listen] : [];
	const size = Math.min(...(words.length ? words.map((w) => fit(w, c.phase === 'hook' ? 330 : 300)) : [100]));
	return (
		<AbsoluteFill style={{background: PAPER, color: INK}}>
			{c.phase === 'hook' ? (
				<>
					<Center top={330}>{words.map((w, i) => row(w, i, size, true))}</Center>
					<div style={{position: 'absolute', left: 0, right: 0, top: 1010, height: 250, background: RED, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: fit(c.hook, 100), fontWeight: 800, letterSpacing: '-0.03em'}}>{c.hook}</div>
					<Center top={1320} style={{display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 26, fontSize: 70, fontWeight: 800}}><Speaker size={70} color={INK} level={c.level(0)} />{c.on}</Center>
				</>
			) : (
				<>
					<div style={{position: 'absolute', left: L, width: W, top: 245, fontSize: fitWhy(c.item.question, {width: W, maxLines: 5, size: 84, minSize: 56, weight: 800}).size, fontWeight: 800, lineHeight: 1.08, letterSpacing: '-0.025em', textWrap: 'balance', opacity: c.since.question}}>{c.item.question}</div>
					<div style={{position: 'absolute', left: 0, right: 0, top: 800, height: 600, background: c.count ? INK : RED, color: c.count ? PAPER : INK, display: 'flex', alignItems: 'center', justifyContent: 'center', }}>
						{c.count ? <div style={{fontSize: 620, lineHeight: 1, fontWeight: 800}}>{c.count}</div> : c.listening ? <div>{row(c.listen, 0, size, true)}</div> : <div style={{fontSize: 520, fontWeight: 800, lineHeight: 1}}>?</div>}
					</div>
				</>
			)}
		</AbsoluteFill>
	);
};

/** A chat: somebody sends you a voice message and you have to say who it is. */
const Chat: React.FC<{c: LookCtx}> = ({c}) => {
	const BLUE = '#2C45F5';
	if (c.phase === 'end') return <End c={c} bg={BLUE} fg={SURF} />;
	const bubble: React.CSSProperties = {background: SURF, color: INK, borderRadius: 52, borderBottomLeftRadius: 14, padding: '34px 44px 38px', fontWeight: 600, lineHeight: 1.2, maxWidth: 860, boxSizing: 'border-box'};
	const mine: React.CSSProperties = {...bubble, background: BLUE, color: SURF, borderBottomLeftRadius: 52, borderBottomRightRadius: 14, alignSelf: 'flex-end'};
	const pop = (p: number, right = false): React.CSSProperties => ({opacity: Math.min(1, p * 1.6), transform: `scale(${0.8 + 0.2 * p})`, transformOrigin: right ? '100% 100%' : '0 100%'});
	const heard = c.phase === 'hook' ? Math.min(1, c.frame / 40) : c.phase === 'question' && c.listening ? c.heard : c.phase === 'answer' ? 1 : 0;
	const voiceNote = (
		<div style={{...bubble, width: c.phase === 'hook' ? 920 : 860, maxWidth: 920, display: 'flex', alignItems: 'center', gap: 32, padding: '48px 48px', transform: `scale(${1 + c.level(0) * 0.045}) rotate(${Math.sin(c.frame * 1.9) * c.level(0) * 1.2}deg)`}}>
			<div style={{width: 128, height: 128, borderRadius: 64, background: BLUE, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0}}><Speaker size={62} color={SURF} level={c.level(0)} /></div>
			<Bars bars={Array.from({length: c.phase === 'question' ? c.item.clip.plays : 1}, () => c.item.clip.bars.filter((_, i) => c.phase !== 'question' || i % c.item.clip.plays === 0)).flat()} heard={heard} color={INK} height={c.phase === 'hook' ? 260 : 130} w={10} />
		</div>
	);
	return (
		<AbsoluteFill style={{background: '#7FA4FF', color: INK}}>
			<div style={{position: 'absolute', left: 0, right: 0, top: 0, height: 460, background: SURF}}>
				<div style={{position: 'absolute', left: L, bottom: 36, display: 'flex', alignItems: 'center', gap: 34}}>
					<div style={{width: 160, height: 160, borderRadius: 80, background: '#FFD23F', display: 'flex', alignItems: 'center', justifyContent: 'center'}}><Monkey size={120} mood="thinking" /></div>
					<div>
						<div style={{fontSize: 92, fontWeight: 800, letterSpacing: '-0.03em', lineHeight: 1}}>{c.title.join(' ')}</div>
						<div style={{fontSize: 46, fontWeight: 600, color: BLUE, marginTop: 10}}>{c.phase === 'hook' ? c.on : c.count ? `${c.guess} ${c.count}` : c.listening ? c.listen : 'Trubbo'}</div>
					</div>
				</div>
			</div>
			<div style={{position: 'absolute', left: L, width: W, top: 510, display: 'flex', flexDirection: 'column', gap: 30, alignItems: 'flex-start'}}>
				{c.phase !== 'answer' ? voiceNote : null}
				{c.phase === 'hook' ? <div style={{...bubble, fontSize: fitWhy(c.hook, {width: 760, maxLines: 1, size: 116, minSize: 60, weight: 800}).size, fontWeight: 800, letterSpacing: '-0.03em', whiteSpace: 'nowrap'}}>{c.hook}</div> : null}
				{c.phase === 'hook' ? <div style={{...mine, ...pop(Math.min(1, Math.max(0, (c.frame - 24) / 8)), true), fontSize: 90, fontWeight: 800}}>{c.on}</div> : null}
				{c.phase === 'question' ? <div style={{...bubble, ...pop(c.since.question), fontSize: fitWhy(c.item.question, {width: 760, maxLines: 5, size: 70, minSize: 48, weight: 600}).size}}>{c.item.question}</div> : null}
				{c.phase === 'question' && c.listening ? (
					<div style={{...mine, ...pop(c.since.listen, true), fontSize: 90, fontWeight: 800, minWidth: 220, textAlign: 'center'}}>{c.count ?? <span style={{letterSpacing: 10}}>{'...'.slice(0, 1 + (Math.floor(c.frame / 10) % 3))}</span>}</div>
				) : null}
				{c.phase === 'answer' ? (
					<>
						<div style={{...bubble, ...pop(c.since.answer), padding: 28, width: 800, background: SURF}}>
							<div style={{background: '#FFD23F', borderRadius: 34, padding: '20px 0'}}><SoundArt name={c.item.art} accent={BLUE} width={744} /></div>
							<div style={{fontSize: fitWhy(c.item.answer, {width: 720, maxLines: 1, size: 120, minSize: 60, weight: 800}).size, fontWeight: 800, letterSpacing: '-0.03em', padding: '16px 14px 0', lineHeight: 1.1}}>{c.item.answer}</div>
						</div>
						<div style={{...bubble, ...pop(c.since.why), fontSize: 42}}>{c.item.explanation}{c.item.credit ? <div style={{fontSize: 22, marginTop: 10}}>{c.item.credit}</div> : null}</div>
					</>
				) : null}
			</div>
		</AbsoluteFill>
	);
};

export const LOOKS: Record<LookName, React.FC<{c: LookCtx}>> = {photo: Photo, night: Night, letters: Letters, chat: Chat};
