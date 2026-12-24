// Proposals for the app, drawn over its real layout (402 x 874 pt, light): the monkey uses the space that is
// empty today. Preview only; in the app it would be a short transparent clip, no 3D engine.
import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame} from 'remotion';
import {blinkAt, pop, ramp} from './kit';
import {Monkey3D, type MonkeyPose} from './Monkey3D';
import {Stage} from './Stage';

const INK = '#111216';
const MUTED = '#4C505C';
const PAGE = '#E8EAEE';
const OK = '#0A6B4C';
const MISS = '#B8235F';
const K = 2;
const SYS = '-apple-system, "SF Pro Text", sans-serif';
const RT = '"Rethink Sans"';

const Phone: React.FC<{children: React.ReactNode}> = ({children}) => (
	<AbsoluteFill style={{background: PAGE}}>
		<div style={{width: 402, height: 874, position: 'relative', transform: `scale(${K})`, transformOrigin: '0 0', fontFamily: SYS, color: INK, overflow: 'hidden'}}>{children}</div>
	</AbsoluteFill>
);
const Box: React.FC<{x: number; y: number; w?: number; h?: number; style?: React.CSSProperties; children?: React.ReactNode}> = ({x, y, w, h, style, children}) => (
	<div style={{position: 'absolute', left: x, top: y, width: w, height: h, ...style}}>{children}</div>
);
const Pill: React.FC<{x: number; w: number; dark?: boolean; children: React.ReactNode; press?: number}> = ({x, w, dark = true, children, press = 0}) => (
	<Box x={x} y={802} w={w} h={56} style={{borderRadius: 28, background: dark ? 'rgba(17,18,22,.92)' : '#FFF', color: dark ? '#FFF' : INK, fontWeight: 600, fontSize: 17, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${1 - 0.04 * press})`}}>
		{children}
	</Box>
);
/** The monkey in a transparent window of the screen; `rise` 0 = ducked below the window's edge. */
const Peek: React.FC<{x: number; y: number; w: number; h: number; pose: MonkeyPose; rise: number; zoom?: number}> = ({x, y, w, h, pose, rise, zoom = 1}) => (
	<Box x={x} y={y} w={w} h={h} style={{overflow: 'hidden'}}>
		<div style={{width: w * K, height: h * K, transform: `scale(${1 / K})`, transformOrigin: '0 0', position: 'relative'}}>
			<Stage camera={[0, 0, 15 / zoom]} lookAt={[0, 0, 0]} fov={26} floorY={null} box={{width: w * K, height: h * K}}>
				<Monkey3D position={[0, -0.95 - (1 - rise) * 4.6, 0]} pose={pose} />
			</Stage>
		</div>
	</Box>
);

const Progress: React.FC<{n: number; score: number; fresh: number}> = ({n, score, fresh}) => (
	<>
		{Array.from({length: 10}, (_, i) => (
			<Box key={i} x={20 + i * 32.6} y={14} w={29} h={4} style={{borderRadius: 2, background: '#C4C7CE', overflow: 'hidden'}}>
				<div style={{height: '100%', width: `${i < n - 1 ? 100 : i === n - 1 ? fresh * 100 : 0}%`, background: INK}} />
			</Box>
		))}
		<Box x={350} y={6} w={38} style={{fontSize: 13, fontWeight: 600, textAlign: 'right', fontVariantNumeric: 'tabular-nums'}}>{score}/10</Box>
	</>
);
const Label: React.FC<{children: React.ReactNode}> = ({children}) => <div style={{fontSize: 12, fontWeight: 600, letterSpacing: 0.9, color: MUTED}}>{children}</div>;

const TURN = 118;
export const ResultMoment: React.FC = () => {
	const all = useCurrentFrame();
	const right = all < TURN;
	const frame = right ? all : all - TURN;
	const card = pop(frame, 0, 16);
	const draw = ramp(frame, 5, 15, Easing.out(Easing.cubic));
	const streak = pop(frame, 20, 8);
	const strike = ramp(frame, 8, 24, Easing.inOut(Easing.quad));
	const truth = pop(frame, 28, 14);
	const up = pop(frame, right ? 12 : 22, right ? 9 : 14);
	const out = 1 - ramp(frame, TURN - 12, TURN - 4, Easing.in(Easing.cubic));
	const cheer = right ? ramp(frame, 14, 20) * (1 - ramp(frame, 62, 76)) : 0;
	const wave = Math.sin(frame * 0.55);
	const shrug = right ? 0 : ramp(frame, 40, 50) * (1 - ramp(frame, 78, 90));
	return (
		<Phone>
			<Progress n={right ? 4 : 5} score={right ? 3 : 3} fresh={ramp(frame, 4, 14)} />
			<Box x={14} y={36} w={374} h={750} style={{background: '#FFF', borderRadius: 32, transform: `translateX(${(1 - card) * 60}px)`, opacity: Math.min(1, card * 2)}}>
				<Box x={20} y={16} w={334} style={{display: 'flex', alignItems: 'center', gap: 8, color: right ? OK : MISS, fontWeight: 600, fontSize: 16}}>
					<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
						<path d={right ? 'M2.5 9.8 L7 14.5 L15.5 3.8' : 'M3 3 L15 15 M15 3 L3 15'} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
					</svg>
					{right ? 'Správne' : 'Nesprávne'}
					{right ? <span style={{transform: `scale(${streak})`, transformOrigin: '0 60%', opacity: Math.min(1, streak * 3)}}>· 3 za sebou</span> : null}
				</Box>
				<Box x={20} y={48} w={334} style={{fontFamily: RT, fontWeight: 700, fontSize: 38, lineHeight: 1.18, letterSpacing: -0.8, color: right ? OK : MISS}}>
					{right ? (
						'Koala'
					) : (
						<span style={{backgroundImage: 'linear-gradient(currentColor,currentColor)', backgroundRepeat: 'no-repeat', backgroundPosition: '0 58%', backgroundSize: `${strike * 100}% 3px`}}>Myslím, že Peter</span>
					)}
				</Box>
				{right ? null : (
					<Box x={20} y={108} w={334} style={{opacity: Math.min(1, truth * 1.6), transform: `translateY(${(1 - truth) * 10}px)`}}>
						<Label>SPRÁVNA ODPOVEĎ</Label>
						<div style={{fontFamily: RT, fontWeight: 700, fontSize: 22, marginTop: 4}}>Sirius Black</div>
					</Box>
				)}
				<Box x={20} y={right ? 112 : 176} w={334} style={{borderTop: '1px solid #DFE1E6', paddingTop: 12}}>
					<Label>PREČO</Label>
					<div style={{fontSize: 16, lineHeight: 1.34, marginTop: 3}}>
						{right
							? 'Odtlačky prstov má takmer na nerozoznanie od našich. Vyvinuli sa jej nezávisle od nás, asi aby sa lepšie držala konárov.'
							: 'Kúzelnú metlu dostal Harry na Vianoce bez podpisu. Poslal mu ju jeho krstný otec.'}
					</div>
				</Box>
				<Peek
					x={47}
					y={right ? 372 : 392}
					w={280}
					h={right ? 320 : 300}
					rise={up * out}
					pose={{
						mouth: right ? 0.75 * cheer : 0,
						smile: right ? 1.3 : 0.55 + 0.4 * ramp(frame, 60, 80),
						brow: right ? 0.8 : 0.45 + 0.4 * shrug,
						browTilt: right ? 0 : 0.5 - 0.6 * shrug,
						eyeSize: 1 + 0.08 * cheer,
						eyeOpen: blinkAt(frame, [40, 92]),
						gazeY: right ? 0.6 * (1 - ramp(frame, 60, 70)) : 0.7 * (1 - ramp(frame, 40, 46)),
						roll: right ? 0.06 * wave * cheer : 0.16 * shrug,
						leftHand: right ? [-1.55 - 0.25 * cheer, -2.9 + (2.7 + 0.25 * wave) * cheer, 0.95] : [-1.5 - 0.45 * shrug, -2.9 + 1.3 * shrug, 1.0],
						rightHand: right ? [1.55 + 0.25 * cheer, -2.9 + (2.7 - 0.25 * wave) * cheer, 0.95] : [1.5 + 0.45 * shrug, -2.9 + 1.3 * shrug, 1.0],
					}}
				/>
				<Box x={0} y={692} w={374} h={58} style={{background: '#FFF', borderRadius: '0 0 32px 32px'}} />
				<Box x={20} y={700} style={{background: PAGE, borderRadius: 18, padding: '8px 14px', fontSize: 14, fontWeight: 600}}>Zobraz otázku</Box>
				<Box x={230} y={708} w={126} style={{textAlign: 'right', fontSize: 13, fontWeight: 600, color: MUTED}}>Overené · zdroj ›</Box>
			</Box>
			<Pill x={14} w={374}>Ďalej →</Pill>
		</Phone>
	);
};

const HITS = [1, 1, 0, 1, 1, 0, 1, 1, 1, 1];
const QS: [string, string][] = [
	['Ktorá planéta je najväčšia?', 'Jupiter'],
	['V ktorom meste stojí Colosseum?', 'Rím'],
	['Kto namaľoval Hviezdnu noc?', 'Vincent van Gogh'],
	['Ktorý oceán je najväčší?', 'Tichý oceán'],
	['Akou menou sa platí v Japonsku?', 'Jen'],
	['Ktorá rieka tečie cez Paríž?', 'Seina'],
	['Hlavné mesto Kanady?', 'Ottawa'],
	['Najvyššia hora sveta?', 'Mount Everest'],
];
export const RoundEndMoment: React.FC = () => {
	const frame = useCurrentFrame();
	const at = (i: number) => 14 + i * 4;
	const flip = (i: number) => ramp(frame, at(i), at(i) + 8, Easing.inOut(Easing.quad));
	const score = HITS.reduce((n, h, i) => n + (h && frame >= at(i) + 5 ? 1 : 0), 0);
	const last = HITS.reduce((n, h, i) => (h && frame >= at(i) + 5 ? at(i) + 5 : n), -99);
	const bump = Math.max(0, 1 - (frame - last) / 6);
	const line = pop(frame, 62, 14);
	const up = pop(frame, 58, 9);
	const cheer = ramp(frame, 62, 68) * (1 - ramp(frame, 118, 132));
	const wave = Math.sin(frame * 0.55);
	return (
		<Phone>
			<Box x={20} y={16} style={{fontSize: 22, fontWeight: 500}}>✕</Box>
			<Box x={16} y={60}><Label>ZEMEPIS</Label></Box>
			<Box x={16} y={78} style={{display: 'flex', alignItems: 'baseline', gap: 10, fontFamily: RT}}>
				<span style={{fontSize: 60, fontWeight: 800, letterSpacing: -2, lineHeight: 1.1, display: 'inline-block', transform: `scale(${1 + 0.09 * bump})`, transformOrigin: '0 80%', fontVariantNumeric: 'tabular-nums'}}>{score}</span>
				<span style={{fontSize: 22, fontWeight: 700, color: MUTED}}>z 10</span>
			</Box>
			<Box x={16} y={150} style={{fontSize: 14, color: MUTED}}>Správne {score} · Nesprávne {HITS.reduce((n, h, i) => n + (!h && frame >= at(i) + 5 ? 1 : 0), 0)}</Box>
			<Box x={16} y={176} w={250} style={{fontSize: 15, fontWeight: 600, opacity: Math.min(1, line * 1.5), transform: `translateY(${(1 - line) * 8}px)`}}>Najťažšia uhádnutá: Rím</Box>
			{HITS.map((h, i) => {
				const p = flip(i);
				const face = p > 0.5;
				return (
					<Box key={i} x={16 + i * 37.4} y={212} w={33} h={36} style={{borderRadius: 9, transform: `scaleY(${Math.max(0.04, Math.abs(1 - 2 * p))})`, background: face && h ? INK : face ? PAGE : '#D3D6DC', border: face && !h ? '1.5px solid #8A8E99' : '1.5px solid transparent', color: h ? '#FFF' : MUTED, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 15, fontWeight: 700, boxSizing: 'border-box'}}>
						{face ? (h ? '✓' : '✕') : ''}
					</Box>
				);
			})}
			<Peek
				x={236}
				y={18}
				w={160}
				h={190}
				rise={up}
				zoom={1.02}
				pose={{mouth: 0.75 * cheer, smile: 1.3, brow: 0.7, eyeOpen: blinkAt(frame, [100, 140]), roll: 0.06 * wave * cheer, leftHand: [-1.55 - 0.2 * cheer, -2.9 + (2.7 + 0.25 * wave) * cheer, 0.95], rightHand: [1.55 + 0.2 * cheer, -2.9 + (2.7 - 0.25 * wave) * cheer, 0.95], gazeX: -0.4 * ramp(frame, 120, 130)}}
			/>
			<Box x={16} y={270}><Label>OTÁZKY</Label></Box>
			<Box x={16} y={294} w={370} h={600} style={{background: '#FFF', borderRadius: 26}}>
				{QS.map(([q, a], i) => (
					<Box key={i} x={20} y={12 + i * 67} w={330} style={{borderBottom: '1px solid #E4E6EA', height: 56}}>
						<div style={{position: 'absolute', left: 0, top: 6, color: HITS[i] ? OK : MUTED, fontWeight: 700}}>{HITS[i] ? '✓' : '✕'}</div>
						<div style={{marginLeft: 32, fontSize: 13, color: MUTED}}>{q}</div>
						<div style={{marginLeft: 32, fontSize: 16, fontWeight: 600, marginTop: 3}}>{a}</div>
					</Box>
				))}
			</Box>
			<Pill x={14} w={284}>Ďalší kvíz</Pill>
			<Pill x={308} w={80} dark={false}>Úvod</Pill>
		</Phone>
	);
};

export const HomeMoment: React.FC = () => {
	const frame = useCurrentFrame();
	const tap = 92;
	const timed = ramp(frame, tap, tap + 5);
	const press = ramp(frame, 146, 149) * (1 - ramp(frame, 150, 154));
	const go = ramp(frame, 150, 164, Easing.in(Easing.back(2)));
	const up = pop(frame, 6, 10);
	const look = ramp(frame, tap - 4, tap + 2) * (1 - ramp(frame, 122, 130));
	const dots: [number, number, number][] = [[300, 100, tap], [201, 830, 148]];
	const tile = (x: number, name: string, sub: string, on: number) => (
		<Box x={x} y={12} w={182} h={140} style={{background: '#FFF', borderRadius: 24, boxSizing: 'border-box', border: `2.5px solid rgba(17,18,22,${on})`}}>
			<Box x={14} y={84} style={{fontSize: 17, fontWeight: 600}}>{name}</Box>
			<Box x={14} y={109} style={{fontSize: 13, color: MUTED}}>{sub}</Box>
			<Box x={146} y={10} w={23} h={23} style={{borderRadius: 12, background: on > 0.5 ? INK : '#FFF', border: '1.5px solid #D8DBE1', color: '#FFF', fontSize: 13, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', boxSizing: 'border-box'}}>{on > 0.5 ? '✓' : ''}</Box>
		</Box>
	);
	return (
		<Phone>
			{tile(16, 'Hlasom', 'Počúva povely', 1)}
			{tile(204, 'Na čas', timed > 0.5 ? '10 sekúnd' : 'Bez odpočtu', timed)}
			<Box x={38} y={30} w={34} h={48}>
				<svg viewBox="0 0 34 48" width="34" height="48"><rect x="9" y="1" width="16" height="27" rx="8" fill="#2EC493" /><path d="M4 21a13 13 0 0 0 26 0M17 34v10M9 45h16" stroke="#1B2359" strokeWidth="2.4" fill="none" strokeLinecap="round" /></svg>
			</Box>
			<Box x={226} y={32} w={46} h={46}>
				<svg viewBox="0 0 46 46" width="46" height="46"><rect x="19" y="0" width="8" height="8" rx="2" fill="#8D90B5" /><circle cx="23" cy="26" r="19" fill="#F6A9C9" /><path d={`M23 26 L${23 + 12 * Math.sin(0.8 + timed * 6.28)} ${26 - 12 * Math.cos(0.8 + timed * 6.28)}`} stroke="#1B2359" strokeWidth="2.6" strokeLinecap="round" /></svg>
			</Box>
			<Box x={16} y={164} w={370} h={188} style={{background: '#FFF', borderRadius: 26}}>
				<Box x={16} y={16} style={{fontSize: 17}}>Kategória</Box>
				<Box x={190} y={16} w={164} style={{fontSize: 17, textAlign: 'right', color: MUTED}}>Všetky ›</Box>
				<Box x={16} y={62} style={{fontSize: 17}}>Náročnosť</Box>
				<Box x={16} y={90} w={338} h={34} style={{background: '#E9EAED', borderRadius: 17, display: 'flex', fontSize: 13, fontWeight: 500, alignItems: 'center'}}>
					{['Ľahká', 'Stredná', 'Ťažká', 'Mix'].map((x, i) => (
						<div key={x} style={{flex: 1, textAlign: 'center', margin: 3, padding: '6px 0', borderRadius: 14, background: i === 3 ? '#FFF' : undefined}}>{x}</div>
					))}
				</Box>
				<Box x={16} y={146} style={{fontSize: 17}}>Hlasitosť</Box>
				<Box x={100} y={155} w={254} h={5} style={{borderRadius: 3, background: 'linear-gradient(90deg,#111216 68%,#DDDFE4 68%)'}} />
				<Box x={262} y={146} w={23} h={23} style={{borderRadius: 12, background: '#FFF', border: '1.5px solid #111216', boxSizing: 'border-box'}} />
			</Box>
			<Box x={0} y={368} w={402} style={{textAlign: 'center', fontSize: 14, fontWeight: 600, color: MUTED}}>Všetky nastavenia kvízu ⌄</Box>
			<Peek
				x={51}
				y={486}
				w={300}
				h={320}
				rise={Math.max(-0.2, up * (1 - go))}
				zoom={1.12}
				pose={{
					smile: 1.1 + 0.2 * look,
					brow: 0.3 + 0.5 * look,
					gazeX: 0.6 * look + 0.35 * Math.sin(frame * 0.045) * (1 - look),
					gazeY: 0.95 * look - 0.7 * ramp(frame, 140, 146),
					yaw: 0.2 * look + 0.1 * Math.sin(frame * 0.045) * (1 - look),
					pitch: -0.12 * look,
					eyeOpen: blinkAt(frame, [34, 78, 128]),
					squash: 1 + 0.008 * Math.sin(frame * 0.12) - 0.07 * press,
					leftHand: [-1.35, -2.55, 1.15],
					rightHand: [1.35, -2.55, 1.15],
				}}
			/>
			<Pill x={14} w={374} press={press}>Štart</Pill>
			{dots.map(([x, y, t]) => {
				const o = interpolate(frame, [t - 5, t, t + 4, t + 10], [0, 0.35, 0.35, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
				return <Box key={t} x={x - 22} y={y - 22} w={44} h={44} style={{borderRadius: 22, background: INK, opacity: o}} />;
			})}
		</Phone>
	);
};
