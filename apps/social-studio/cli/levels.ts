// How loud a voice clip is on every video frame, 0..1 of its own loud level; it opens the mascot's mouth.
import {execFileSync} from 'node:child_process';

export function voiceLevels(file: string, fps = 30): number[] {
	const pcm = execFileSync('ffmpeg', ['-loglevel', 'error', '-i', file, '-ac', '1', '-ar', '12000', '-f', 's16le', '-'], {maxBuffer: 1 << 26});
	const s = new Int16Array(pcm.buffer, pcm.byteOffset, pcm.length >> 1);
	const n = 12000 / fps;
	const rms = Array.from({length: Math.ceil(s.length / n)}, (_, i) => Math.sqrt(s.subarray(i * n, (i + 1) * n).reduce((a, v) => a + v * v, 0) / n));
	const top = [...rms].sort((a, b) => a - b)[Math.floor(rms.length * 0.92)] || 1;
	return rms.map((v) => Math.round(Math.min(1, v / top) * 100) / 100);
}
