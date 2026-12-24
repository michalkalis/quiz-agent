// Sound effects made in code (the ElevenLabs key has no sound-effects permission, and this way they are
// free and ours): each returns mono samples at 44.1 kHz.
const SR = 44100;
const make = (s: number, f: (t: number, i: number) => number) => Float32Array.from({length: Math.round(SR * s)}, (_, i) => f(i / SR, i));
let seed = 7;
const noise = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) * 2 - 1;

/** Noise through a band-pass whose centre follows `hz(t)`. */
const swept = (s: number, hz: (t: number) => number, amp: (t: number) => number, q = 1.4) => {
	let [lp, bp] = [0, 0];
	return make(s, (t) => {
		const f = 2 * Math.sin((Math.PI * Math.min(9000, hz(t))) / SR);
		const hp = noise() - lp - bp / q;
		bp += f * hp;
		lp += f * bp;
		return bp * amp(t);
	});
};
const mix = (...xs: Float32Array[]) => make(Math.max(...xs.map((x) => x.length)) / SR, (_, i) => xs.reduce((a, x) => a + (x[i] ?? 0), 0));
const bell = (t: number, at: number, w: number) => Math.exp(-(((t - at) / w) ** 2));

export const SFX: Record<string, () => Float32Array> = {
	whoosh: () => swept(0.8, (t) => 500 + 3200 * bell(t, 0.3, 0.16), (t) => 0.9 * bell(t, 0.32, 0.15)),
	flash: () =>
		mix(
			swept(0.7, () => 5200, (t) => (t < 0.004 ? 1 : Math.exp(-t * 38)), 0.9),
			make(0.7, (t) => (t > 0.05 ? 0.25 * Math.sin(2 * Math.PI * (2400 + 5200 * t) * t) * Math.exp(-(t - 0.05) * 9) : 0)),
		),
	pop: () => make(0.16, (t) => 0.8 * Math.sin(2 * Math.PI * (280 * t + 1500 * t * t)) * Math.exp(-t * 26)),
	smash: () => mix(swept(0.35, () => 2600, (t) => 1.4 * Math.exp(-t * 60), 1), make(0.35, (t) => 0.8 * Math.sin(2 * Math.PI * 190 * t) * Math.exp(-t * 24))),
	tick: () => make(0.08, (t) => 0.5 * Math.sin(2 * Math.PI * 1150 * t) * Math.exp(-t * 70)),
	win: () => mix(...[523.25, 659.25, 783.99, 1046.5].map((hz, k) => make(1.1, (t) => (t < k * 0.085 ? 0 : 0.22 * (Math.sin(2 * Math.PI * hz * t) + 0.35 * Math.sin(4 * Math.PI * hz * t)) * Math.exp(-(t - k * 0.085) * 5.5))))),
};

/** 16-bit mono WAV, peak at -3 dBFS. */
export const wav = (x: Float32Array): Buffer => {
	const peak = x.reduce((a, v) => Math.max(a, Math.abs(v)), 1e-6);
	const b = Buffer.alloc(44 + x.length * 2);
	b.write('RIFF', 0);
	b.writeUInt32LE(36 + x.length * 2, 4);
	b.write('WAVEfmt ', 8);
	b.writeUInt32LE(16, 16);
	b.writeUInt16LE(1, 20);
	b.writeUInt16LE(1, 22);
	b.writeUInt32LE(SR, 24);
	b.writeUInt32LE(SR * 2, 28);
	b.writeUInt16LE(2, 32);
	b.writeUInt16LE(16, 34);
	b.write('data', 36);
	b.writeUInt32LE(x.length * 2, 40);
	x.forEach((v, i) => b.writeInt16LE(Math.round((v / peak) * 0.707 * 32767), 44 + i * 2));
	return b;
};
