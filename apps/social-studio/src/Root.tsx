import React from 'react';
import {Composition, Still, type CalculateMetadataFunction} from 'remotion';
import {AppDemo, appDemoFrames} from './AppDemo';
import {CarouselSlide} from './CarouselSlide';
import type {AppDemoProps} from './demoTypes';
import {Pinned, pinnedSeconds, type PinnedProps} from './Pinned';
import {Reel} from './Reel';
import {Round} from './Round';
import {HOOK_SOLO_MS, LEAD_MS, reelTimeline, roundTimeline} from './timing';
import {loadBrandFonts} from './theme';
import {HomeMoment, ResultMoment, RoundEndMoment} from './three/AppMoments';
import {Koala3D, koalaFrames} from './three/Koala3D';
import {HostRound} from './host/HostRound';
import {HOST_PX, PlushSheet} from './host/PlushSheet';
import {LIBRARY} from './host/poses';
import {DRAWN, FRAMING, LOOK_FPS, timelineOf, type LookName} from './looks/acting';
import {LookRound} from './looks/LookRound';
import {LookSheet, type LookSheetProps} from './looks/LookSheet';
import {Look} from './three/Look';
import {Race3D, raceFrames} from './three/Race3D';
import {Same3D, sameFrames} from './three/Same3D';
import type {SceneProps} from './three/types';
import type {CarouselSlideProps, Host, ReelProps, RoundProps} from './types';

loadBrandFonts();

const FPS = 30;

// Preview data for `npm run studio` only; real renders pass props from the CLI.
const sampleWords = (text: string, wps = 2.8) =>
	text.split(/\s+/).map((w, i) => ({text: w, startMs: Math.round((i / wps) * 1000)}));

const FIVE_SAMPLE: ReelProps = {
	q: {
		id: 'preview',
		language: 'en',
		category: 'science-nature',
		question: "The word 'galaxy' comes from an Ancient Greek word for an everyday drink. Which drink?",
		answer: 'Milk',
		why: "The Greeks saw the pale band across the night sky as spilled milk, and called it 'galaxias' from 'gala', meaning milk.",
		explanation: "The Greeks saw the pale band across the night sky as spilled milk, and called it 'galaxias' from 'gala', meaning milk. Our own galaxy kept the image: the Milky Way.",
		options: [],
		correctIndex: null,
		labels: [],
	},
	audio: null,
	words: sampleWords("The word 'galaxy' comes from an Ancient Greek word for an everyday drink. Which drink?"),
	questionMs: 5500,
	optionsAtMs: 0,
	optionAtMs: [],
	hookIndex: 0,
	style: {opening: 'solo', explain: 'card'},
	answer: {audio: null, ms: 1200},
	explain: {
		audio: null,
		words: sampleWords("The Greeks saw the pale band across the night sky as spilled milk, and called it 'galaxias' from 'gala', meaning milk. Our own galaxy kept the image: the Milky Way."),
		parts: [
			{text: "The Greeks saw the pale band across the night sky as spilled milk, and called it 'galaxias' from 'gala', meaning milk.", firstWord: 0},
			{text: 'Our own galaxy kept the image: the Milky Way.', firstWord: 21},
		],
		ms: 10500,
	},
};

const ABC_SAMPLE: ReelProps = {
	...FIVE_SAMPLE,
	q: {
		...FIVE_SAMPLE.q,
		category: 'entertainment',
		question: 'Today San Diego Comic-Con draws well over 100,000 fans. Roughly how many people came to the very first one in 1970?',
		answer: 'About 300',
		why: 'About 300 comic fans met in a hotel basement in 1970.',
		explanation: 'About 300 comic fans met in a hotel basement in 1970.',
		options: ['About 30', 'About 300', 'About 3,000', 'About 30,000'],
		correctIndex: 1,
		labels: ["1", "2", "3"],
	},
	words: sampleWords('Today San Diego Comic-Con draws well over 100,000 fans. Roughly how many people came to the very first one in 1970?'),
	questionMs: 7500,
	optionsAtMs: 5000,
	optionAtMs: [5000, 5800, 6600, 7400],
};

const reelMetadata: CalculateMetadataFunction<ReelProps> = ({props}) => ({
	durationInFrames: Math.ceil(
		(reelTimeline(props.style, props.questionMs + (props.style.opening === 'intro' ? 0 : LEAD_MS), props.explain.ms, props.answer.ms, props.q.explanation.length).totalMs / 1000) * FPS,
	),
});

const ROUND_SAMPLE: RoundProps = {
	items: [FIVE_SAMPLE, FIVE_SAMPLE, FIVE_SAMPLE].map((p) => ({q: p.q, audio: null, words: p.words, questionMs: p.questionMs, answerAudio: null, answerMs: 900})),
	hookIndex: 0,
	opening: 'solo',
};

const roundMetadata: CalculateMetadataFunction<RoundProps> = ({props}) => ({
	durationInFrames: Math.ceil(
		(roundTimeline(
			props.items.map((it) => it.questionMs),
			props.items.map((it) => ({answerMs: it.answerMs, whyChars: it.q.explanation.length})),
			props.opening === 'solo' ? HOOK_SOLO_MS : 0,
		).totalMs /
			1000) *
			FPS,
	),
});

// Preview data for `npm run studio` only; renders pass a script with --props (demo/example-en.json).
const DEMO_SAMPLE: AppDemoProps = {
	language: 'en',
	recording: 'demo/placeholder.mp4',
	recordingSize: {w: 660, h: 1434},
	segments: [{from: 0, to: 6}],
	captions: [{from: 0.5, to: 3, text: 'Answer out loud.', kind: 'voice'}],
	endCard: true,
};

const FiveSeconds: React.FC<ReelProps> = (p) => <Reel {...p} variant="five" />;
const ABC: React.FC<ReelProps> = (p) => <Reel {...p} variant="abc" />;

export const RemotionRoot: React.FC = () => (
	<>
		<Composition id="Koala3D" component={Koala3D} width={1080} height={1920} fps={FPS} durationInFrames={60} defaultProps={{language: 'en', clips: {}, sfx: {}} as SceneProps} calculateMetadata={({props}) => ({durationInFrames: props.clips.q ? koalaFrames(props) : 60})} />
		<Composition id="Race3D" component={Race3D} width={1080} height={1920} fps={FPS} durationInFrames={60} defaultProps={{language: 'sk', clips: {}, sfx: {}} as SceneProps} calculateMetadata={({props}) => ({durationInFrames: props.clips.q ? raceFrames(props) : 60})} />
		<Composition id="Same3D" component={Same3D} width={1080} height={1920} fps={FPS} durationInFrames={60} defaultProps={{language: 'sk', clips: {}, sfx: {}} as SceneProps} calculateMetadata={({props}) => ({durationInFrames: props.clips.rule ? sameFrames(props) : 60})} />
		<Composition id="AppResult" component={ResultMoment} width={804} height={1748} fps={FPS} durationInFrames={236} />
		<Composition id="AppRoundEnd" component={RoundEndMoment} width={804} height={1748} fps={FPS} durationInFrames={165} />
		<Composition id="AppHome" component={HomeMoment} width={804} height={1748} fps={FPS} durationInFrames={176} />
		<Composition id="PlushSheet" component={PlushSheet} width={HOST_PX} height={HOST_PX} fps={30} durationInFrames={LIBRARY.length} />
		<Composition
			id="LookSheet"
			component={LookSheet}
			width={1080}
			height={1920}
			fps={LOOK_FPS}
			durationInFrames={1}
			defaultProps={{look: 'podcast', part: 'back', item: ROUND_SAMPLE.items[0]} as LookSheetProps}
			calculateMetadata={({props}) => ({
				durationInFrames: props.part === 'mascot' ? Math.ceil((timelineOf(props.item).totalMs / 1000) * LOOK_FPS) + 1 : 1,
				width: props.part === 'mascot' ? FRAMING[props.look].w * DRAWN : 1080,
				height: props.part === 'mascot' ? FRAMING[props.look].h * DRAWN : 1920,
			})}
		/>
		<Composition
			id="LookRound"
			component={LookRound}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={600}
			defaultProps={{look: 'podcast' as LookName, item: ROUND_SAMPLE.items[0], host: 'plush' as Host}}
			calculateMetadata={({props}) => ({durationInFrames: Math.ceil((timelineOf(props.item).totalMs / 1000) * FPS)})}
		/>
		<Composition id="Look3D" component={Look} width={1080} height={1080} fps={30} durationInFrames={3} />
		<Composition
			id="FiveSeconds"
			component={FiveSeconds}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={510}
			defaultProps={FIVE_SAMPLE}
			calculateMetadata={reelMetadata}
		/>
		<Composition
			id="ABC"
			component={ABC}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={600}
			defaultProps={ABC_SAMPLE}
			calculateMetadata={reelMetadata}
		/>
		<Composition
			id="Round"
			component={Round}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={1500}
			defaultProps={ROUND_SAMPLE}
			calculateMetadata={roundMetadata}
		/>
		<Composition
			id="HostRound"
			component={HostRound}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={1500}
			defaultProps={{...ROUND_SAMPLE, host: 'flat' as const}}
			calculateMetadata={roundMetadata}
		/>
		<Composition
			id="Pinned"
			component={Pinned}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={Math.round(pinnedSeconds(4) * FPS)}
			defaultProps={{language: 'en', shots: ['store/en/01-listening.jpg', 'store/en/02-confirm.jpg', 'store/en/03-result.jpg', 'store/en/04-mcq.jpg']} as PinnedProps}
			calculateMetadata={({props}) => ({durationInFrames: Math.round(pinnedSeconds(props.shots.length) * FPS)})}
		/>
		<Composition
			id="AppDemo"
			component={AppDemo}
			width={1080}
			height={1920}
			fps={FPS}
			durationInFrames={300}
			defaultProps={DEMO_SAMPLE}
			calculateMetadata={({props}) => ({durationInFrames: Math.max(1, appDemoFrames(props, FPS))})}
		/>
		<Still
			id="CarouselSlide"
			component={CarouselSlide}
			width={1080}
			height={1350}
			defaultProps={
				{
					kind: 'cover',
					language: 'en',
					part: 1,
					questions: [FIVE_SAMPLE.q, ABC_SAMPLE.q],
					index: 0,
				} satisfies CarouselSlideProps
			}
		/>
	</>
);
