import type {Language} from '../types';

export type SceneClip = {src: string; ms: number; /** loudness per frame, 0..1 */ levels: number[]; words: {text: string; startMs: number}[]};
export type SceneProps = {language: Language; clips: Record<string, SceneClip>; sfx: Record<string, string>};
