// npm run host [-- --only 0,60]: draws the plush mascot's pose library (src/host/poses.ts) into
// public/host/*.webp (gitignored). Needed once per checkout before `--host plush` renders.
import {execFileSync} from 'node:child_process';
import {existsSync, mkdirSync, rmSync} from 'node:fs';
import path from 'node:path';
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import {LIBRARY} from '../src/host/poses';
import {APP_DIR} from './paths';

const DIR = path.join(APP_DIR, 'public', 'host');
const only = process.argv.includes('--only') ? process.argv[process.argv.indexOf('--only') + 1].split(',').map(Number) : null;
mkdirSync(DIR, {recursive: true});
const file = (i: number) => path.join(DIR, `${LIBRARY[i].name}.webp`);
const queue = (only ?? LIBRARY.map((_, i) => i)).filter((i) => only || !existsSync(file(i)));
console.log(`${queue.length} of ${LIBRARY.length} pictures to draw`);

if (queue.length) {
	const serveUrl = await bundle({entryPoint: path.join(APP_DIR, 'src', 'index.ts')});
	const chromiumOptions = {gl: 'angle'} as const;
	const composition = await selectComposition({serveUrl, id: 'PlushSheet', chromiumOptions});
	const worker = async () => {
		for (let i = queue.shift(); i !== undefined; i = queue.shift()) {
			const png = file(i).replace(/webp$/, 'png');
			await renderStill({serveUrl, composition, frame: i, output: png, imageFormat: 'png', chromiumOptions, timeoutInMilliseconds: 60000});
			execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', png, '-c:v', 'libwebp', '-quality', '88', file(i)]);
			rmSync(png);
		}
	};
	await Promise.all([worker(), worker(), worker()]);
	console.log('✓ public/host');
}
