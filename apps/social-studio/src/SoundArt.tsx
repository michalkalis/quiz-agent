// Drawings for the answers of the sound reels, in the house print look (docs/design/visual-style.md, rule 21):
// one flat accent shape, a navy overprint slightly off register, rounded forms.
import React from 'react';

const NAVY = '#1D2360';
const PAPER = '#F4EFE8';

const over: React.CSSProperties = {mixBlendMode: 'multiply'};
const line = {fill: 'none', stroke: NAVY, strokeWidth: 5, strokeLinecap: 'round', strokeLinejoin: 'round', style: over} as const;
const spots = (at: [number, number, number][]) => at.map(([x, y, r]) => <circle key={`${x}-${y}`} cx={x} cy={y} r={r} fill={NAVY} style={over} />);

/** Drawn in a 240 × 150 box, centred by visual weight (rule 23a). */
const DRAWINGS: Record<string, (accent: string) => React.ReactNode> = {
	penguin: (accent) => (
		<>
			<path d="M120 14 C152 14 160 42 160 78 C160 118 146 138 120 138 C94 138 80 118 80 78 C80 42 88 14 120 14 Z" fill={accent} />
			<path d="M122 50 C144 44 148 66 147 86 C146 116 138 134 122 134 C106 134 98 116 97 86 C96 66 100 44 122 50 Z" fill={PAPER} />
			<path d="M82 66 C66 80 62 98 66 112 C76 106 82 96 84 84 Z M160 66 C176 80 180 98 176 112 C166 106 160 96 158 84 Z" fill={NAVY} style={over} />
			<circle cx="108" cy="42" r="5" fill={NAVY} />
			<circle cx="134" cy="42" r="5" fill={NAVY} />
			<path d="M112 52 L132 52 L122 66 Z" fill="#FF6B2C" />
			<path d="M96 139 H114 M128 139 H146" stroke="#FF6B2C" strokeWidth="8" strokeLinecap="round" />
		</>
	),
	hen: (accent) => (
		<>
			<path d="M50 62 C62 74 78 78 96 72 C108 66 112 52 114 40 C118 20 148 18 152 42 C156 66 152 116 104 118 C66 118 46 96 50 62 Z" fill={accent} />
			<path d="M118 26 C114 14 124 10 128 16 C132 6 142 10 141 18 C150 14 154 24 148 30 Z" fill="#D42A72" />
			<path d="M151 42 L170 48 L151 56 Z" fill="#FF6B2C" />
			<circle cx="136" cy="40" r="4.5" fill={NAVY} />
			<path d="M72 84 C84 106 112 106 122 82 C106 78 88 78 72 84 Z" fill={NAVY} style={over} />
			<path d="M92 118 V136 M112 117 V136" {...line} />
			<path d="M182 88 C196 88 204 108 204 120 C204 132 195 139 182 139 C169 139 160 132 160 120 C160 108 168 88 182 88 Z" fill="#FFFFFF" stroke={NAVY} strokeWidth="5" />
			<path d="M172 118 C171 110 174 102 179 98" {...line} strokeWidth={4} />
		</>
	),
	nokia: (accent) => (
		<>
			<rect x="82" y="8" width="66" height="134" rx="20" fill={accent} />
			<rect x="94" y="28" width="46" height="42" rx="6" fill={NAVY} style={over} />
			<path d="M103 42 H131 V60 H103 Z M103 43 L117 53 L131 43" fill="none" stroke={PAPER} strokeWidth="3.5" strokeLinejoin="round" strokeLinecap="round" />
			<rect x="104" y="80" width="26" height="9" rx="4.5" fill={NAVY} style={over} />
			{spots([102, 117, 132].flatMap((x) => [100, 113, 126].map((y): [number, number, number] => [x, y, 4.2])))}
			<path d="M166 40 a14 14 0 0 1 0 24 M178 28 a30 30 0 0 1 0 48 M64 40 a14 14 0 0 0 0 24 M52 28 a30 30 0 0 0 0 48" {...line} />
		</>
	),
	tower: (accent) => (
		<>
			<path d="M88 58 H152 V142 H88 Z" fill={accent} />
			<path d="M80 60 L120 8 L160 60 Z" fill={NAVY} style={over} />
			<circle cx="121" cy="90" r="24" fill={PAPER} stroke={NAVY} strokeWidth="5" />
			<path d="M121 90 V74 M121 90 H132" {...line} />
			<path d="M108 142 V130 a13 13 0 0 1 26 0 V142 Z" fill={NAVY} style={over} />
			<path d="M176 40 a20 20 0 0 1 0 32 M190 28 a38 38 0 0 1 0 56 M64 40 a20 20 0 0 0 0 32 M50 28 a38 38 0 0 0 0 56" {...line} />
		</>
	),
	jaguar: (accent) => (
		<>
			<circle cx="84" cy="36" r="17" fill={accent} />
			<circle cx="156" cy="36" r="17" fill={accent} />
			<path d="M120 20 C158 20 174 50 172 82 C170 118 148 138 120 138 C92 138 70 118 68 82 C66 50 82 20 120 20 Z" fill={accent} />
			<circle cx="85" cy="37" r="8" fill={NAVY} style={over} />
			<circle cx="157" cy="37" r="8" fill={NAVY} style={over} />
			<ellipse cx="120" cy="112" rx="27" ry="19" fill={PAPER} />
			<circle cx="100" cy="76" r="6.5" fill={NAVY} />
			<circle cx="140" cy="76" r="6.5" fill={NAVY} />
			<path d="M110 97 H130 L120 108 Z" fill={NAVY} />
			<path d="M120 108 V114 M120 114 q-7 8 -14 3 M120 114 q7 8 14 3" {...line} strokeWidth={4} />
			{spots([[120, 36, 5], [104, 42, 4.5], [136, 42, 4.5], [112, 54, 4], [128, 54, 4], [82, 70, 4.5], [158, 70, 4.5], [80, 88, 4.5], [160, 88, 4.5], [86, 106, 4], [154, 106, 4]])}
		</>
	),
	cheetah: (accent) => (
		<>
			<circle cx="82" cy="40" r="15" fill={accent} />
			<circle cx="158" cy="40" r="15" fill={accent} />
			<circle cx="83" cy="41" r="7" fill={NAVY} style={over} />
			<circle cx="157" cy="41" r="7" fill={NAVY} style={over} />
			<path d="M120 20 C156 20 172 48 170 78 C168 114 146 138 120 138 C94 138 72 114 70 78 C68 48 84 20 120 20 Z" fill={accent} />
			<ellipse cx="120" cy="115" rx="25" ry="18" fill={PAPER} />
			<circle cx="103" cy="74" r="6.5" fill={NAVY} />
			<circle cx="137" cy="74" r="6.5" fill={NAVY} />
			<path d="M106 82 C110 90 108 98 104 105 M134 82 C130 90 132 98 136 105" {...line} strokeWidth={4} />
			<path d="M111 99 H129 L120 109 Z" fill={NAVY} />
			<path d="M120 109 V115 M120 115 q-7 8 -14 3 M120 115 q7 8 14 3" {...line} strokeWidth={4} />
			{spots([[120, 34, 3.4], [108, 40, 3.4], [132, 40, 3.4], [114, 50, 3.4], [126, 50, 3.4], [98, 52, 3.4], [142, 52, 3.4], [84, 66, 3.4], [156, 66, 3.4], [82, 82, 3.4], [158, 82, 3.4], [88, 98, 3.2], [152, 98, 3.2]])}
		</>
	),
	train: (accent) => (
		<>
			<path d="M52 122 V54 Q52 34 72 34 H128 C156 34 176 72 180 104 Q181 122 164 122 Z" fill={accent} />
			<path d="M130 50 C144 54 154 68 159 84 H124 V50 Z" fill={NAVY} style={over} />
			<rect x="66" y="50" width="20" height="24" rx="5" fill={NAVY} style={over} />
			<rect x="95" y="50" width="20" height="24" rx="5" fill={NAVY} style={over} />
			<path d="M52 96 H176" {...line} />
			{spots([[78, 124, 10], [110, 124, 10], [148, 124, 10]])}
			<path d="M28 138 H212" {...line} />
			<path d="M192 62 a12 12 0 0 1 0 20 M204 52 a26 26 0 0 1 0 40 M34 58 a22 22 0 0 0 0 30 M14 44 a46 46 0 0 0 0 58" {...line} />
		</>
	),
	cricket: (accent) => (
		<>
			<path d="M34 92 C40 68 90 62 128 74 C146 74 154 88 146 98 C126 112 54 114 34 92 Z" fill={accent} />
			<path d="M40 88 C66 70 104 72 122 82 C104 94 66 98 40 88 Z" fill={NAVY} style={over} />
			<circle cx="136" cy="86" r="4.5" fill={NAVY} />
			<path d="M144 76 C152 58 160 48 170 44 M138 74 C140 56 146 44 152 36" {...line} strokeWidth={4} />
			<path d="M72 104 L48 58 L30 132 M104 106 L96 132 M124 104 L130 132" {...line} />
			<rect x="184" y="22" width="22" height="86" rx="11" fill={PAPER} stroke={NAVY} strokeWidth="5" />
			<circle cx="195" cy="116" r="18" fill="#D42A72" stroke={NAVY} strokeWidth="5" />
			<path d="M195 104 V56" stroke="#D42A72" strokeWidth="9" strokeLinecap="round" />
		</>
	),
};

export const SoundArt: React.FC<{name: string; accent: string; width: number}> = ({name, accent, width}) => {
	const draw = DRAWINGS[name];
	if (!draw) throw new Error(`no drawing called "${name}" in SoundArt.tsx`);
	return (
		<svg viewBox="0 0 240 150" width={width} height={(width * 150) / 240} style={{isolation: 'isolate', display: 'block'}}>
			{draw(accent)}
		</svg>
	);
};
