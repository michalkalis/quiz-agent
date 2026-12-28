// Loudness of a clip for drawing it: one value per window, 0 (silence) to 1 (its loudest window).
const rms = (pcm: Int16Array, from: number, to: number) => {
	let sum = 0;
	for (let i = from; i < to; i++) sum += pcm[i] * pcm[i];
	return Math.sqrt(sum / Math.max(1, to - from));
};

const scaled = (values: number[]) => {
	const top = Math.max(...values, 1);
	return values.map((v) => Math.round((v / top) * 100) / 100);
};

/** One value per window of `size` samples (a video frame). */
export const levelsOf = (pcm: Int16Array, size: number): number[] =>
	scaled(Array.from({length: Math.ceil(pcm.length / size)}, (_, i) => rms(pcm, Math.floor(i * size), Math.min(pcm.length, Math.floor((i + 1) * size)))));

/** The whole clip as `count` bars. */
export const barsOf = (pcm: Int16Array, count: number): number[] => levelsOf(pcm, pcm.length / count).slice(0, count);
