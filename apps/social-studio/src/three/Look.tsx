// The 3D monkey alone on a transparent background: stills for the web and for checking the model.
// npx remotion render src/index.ts Look3D out/look --sequence --image-format=png --gl=angle
import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {Monkey3D, type MonkeyPose} from './Monkey3D';
import {Stage} from './Stage';

export const LOOK_POSES: MonkeyPose[] = [
	{leftHand: [-1.5, -3.2, 0.9], rightHand: [1.7, -0.9, 1.0], yaw: -0.2, smile: 1.2},
	{mouth: 0.8, leftHand: [-1.9, -1.0, 0.8], rightHand: [1.9, -1.0, 0.8], brow: 1, eyeSize: 1.15, roll: 0.1},
	{leftHand: [-1.25, -1.62, 1.2], rightHand: [1.25, -1.62, 1.2], yaw: -0.22, gazeX: -0.5, gazeY: -0.4, brow: 0.5, smile: 1.25},
];
/** One pose per frame. */
export const Look: React.FC = () => (
	<AbsoluteFill>
		<Stage camera={[0, -0.6, 17]} lookAt={[0, -1.4, 0]} floorY={null}>
			<Monkey3D pose={LOOK_POSES[useCurrentFrame() % LOOK_POSES.length]} />
		</Stage>
	</AbsoluteFill>
);
