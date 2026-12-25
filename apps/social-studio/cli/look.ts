// npx tsx cli/look.ts <item.json> --look podcast|bar|text [--frames 0,90] [--out DIR]
// One question in a grown-up look (founder 2026-12-25). Draws the mascot and the room into public/looks/
// (gitignored), then renders the video. --frames draws only those mascot pictures and stops (a quick check).
import {mkdirSync, readFileSync} from 'node:fs';
import path from 'node:path';
import {parseArgs} from 'node:util';
import {bundle} from '@remotion/bundler';
import {renderFrames, renderMedia, renderStill, selectComposition} from '@remotion/renderer';
import type {RoundProps} from '../src/types';
import {APP_DIR} from './paths';

const {values, positionals} = parseArgs({allowPositionals: true, options: {look: {type: 'string', default: 'podcast'}, frames: {type: 'string'}, only: {type: 'string'}, out: {type: 'string', default: 'out/looks'}}});
const item = (JSON.parse(readFileSync(positionals[0], 'utf8')) as RoundProps).items[0];
const look = values.look;
const chromiumOptions = {gl: 'angle'} as const;
const dir = path.join(APP_DIR, 'public', 'looks', look);
const out = path.resolve(values.out);
mkdirSync(dir, {recursive: true});
mkdirSync(out, {recursive: true});
const entry = {entryPoint: path.join(APP_DIR, 'src', 'index.ts')};
let serveUrl = await bundle(entry);

if (values.only !== 'video') {
	if (look !== 'text') {
		for (const part of ['back', 'front']) {
			const inputProps = {look, part, item};
			const composition = await selectComposition({serveUrl, id: 'LookSheet', inputProps, chromiumOptions});
			await renderStill({serveUrl, composition, inputProps, output: path.join(dir, `${part}.png`), imageFormat: 'png', chromiumOptions, timeoutInMilliseconds: 120000});
		}
	}
	const inputProps = {look, part: 'mascot', item};
	const composition = await selectComposition({serveUrl, id: 'LookSheet', inputProps, chromiumOptions});
	const base = {serveUrl, composition, inputProps, imageFormat: 'png' as const, chromiumOptions, timeoutInMilliseconds: 120000};
	if (values.frames) {
		for (const f of values.frames.split(',').map(Number)) await renderStill({...base, frame: f, output: path.join(dir, `m-${String(f).padStart(3, '0')}.png`)});
	} else {
		await renderFrames({...base, outputDir: dir, imageSequencePattern: 'm-[frame].[ext]', concurrency: 2, onStart: () => undefined, onFrameUpdate: (n) => n % 50 === 0 && console.log(`${look} ${n}/${composition.durationInFrames}`)});
	}
}
if (!values.frames) {
	serveUrl = await bundle(entry); // the new pictures are in public/ only now
	const inputProps = {look, item};
	const composition = await selectComposition({serveUrl, id: 'LookRound', inputProps});
	await renderMedia({serveUrl, composition, inputProps, codec: 'h264', outputLocation: path.join(out, `${look}.mp4`), crf: 18});
	console.log(`✓ ${path.join(out, `${look}.mp4`)}`);
}
