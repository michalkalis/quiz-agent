// A flat-colour studio for 3D scenes: the category colour as backdrop and floor, soft key light, soft shadow.
import {useThree} from '@react-three/fiber';
import {ThreeCanvas} from '@remotion/three';
import React, {useLayoutEffect} from 'react';
import {useVideoConfig} from 'remotion';
import * as THREE from 'three';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import type {Vec3} from './Monkey3D';

const Rig: React.FC<{camera: Vec3; lookAt: Vec3; fov: number}> = ({camera, lookAt, fov}) => {
	const {camera: cam, gl, scene} = useThree();
	useLayoutEffect(() => {
		const pm = new THREE.PMREMGenerator(gl);
		scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
		scene.environmentIntensity = 0.42;
		gl.toneMapping = THREE.NoToneMapping;
	}, [gl, scene]);
	const c = cam as THREE.PerspectiveCamera;
	c.position.set(...camera);
	c.fov = fov;
	c.lookAt(...lookAt);
	c.updateProjectionMatrix();
	return null;
};

export const Stage: React.FC<{camera: Vec3; lookAt: Vec3; fov?: number; floorY?: number | null; /** drawn box in px, the whole frame by default */ box?: {width: number; height: number}; children: React.ReactNode}> = ({camera, lookAt, fov = 28, floorY = -4, box, children}) => {
	const video = useVideoConfig();
	const {width, height} = box ?? video;
	return (
		<ThreeCanvas width={width} height={height} shadows="soft" camera={{fov, position: camera, near: 0.1, far: 200}} gl={{antialias: true, alpha: true}} style={{position: 'absolute', left: 0, top: 0, width, height}}>
			<Rig camera={camera} lookAt={lookAt} fov={fov} />
			<ambientLight intensity={0.6} />
			<directionalLight
				position={[4, 13, 7]}
				intensity={1.75}
				castShadow
				shadow-mapSize={[2048, 2048]}
				shadow-camera-left={-9}
				shadow-camera-right={9}
				shadow-camera-top={12}
				shadow-camera-bottom={-9}
				shadow-radius={14}
				shadow-blurSamples={20}
				shadow-bias={-0.0004}
			/>
			<directionalLight position={[-7, 3, -4]} intensity={1.1} color="#FFF1DD" />
			{floorY === null ? null : (
				<mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, floorY, 0]} receiveShadow>
					<planeGeometry args={[80, 80]} />
					<shadowMaterial opacity={0.16} />
				</mesh>
			)}
			{children}
		</ThreeCanvas>
	);
};
