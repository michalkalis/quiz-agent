// The mascot in 3D: the proportions and colours of apps/website/src/mascot.svg, modelled as a soft
// clay toy. Units: 1 = 60 px of the master drawing, origin at the head centre, +z towards the viewer.
import React, {useMemo} from 'react';
import * as THREE from 'three';

const FUR = '#AD4D17';
const FACE = '#D99B57';
const PATCH = '#F1CF97';
const MUZZLE = '#F7E0BC';
const DARK = '#2B1A12';
const MOUTH = '#7A2E16';
const TONGUE = '#E0705A';

export type Vec3 = [number, number, number];
export type MonkeyPose = {
	/** Head turn in radians: yaw (its left/right), pitch (nod, + down), roll (tilt). */
	yaw?: number;
	pitch?: number;
	roll?: number;
	/** Gaze, -1..1 each way. */
	gazeX?: number;
	gazeY?: number;
	/** 1 open, 0 shut. */
	eyeOpen?: number;
	/** 1 = normal, up to 1.35 = surprised. */
	eyeSize?: number;
	/** Brows: + raised, - lowered. `browTilt` + = worried, - = cheeky or cross. */
	brow?: number;
	browTilt?: number;
	/** 0 shut .. 1 wide open (drive it from the voice level). */
	mouth?: number;
	/** Closed-mouth smile width, 0.4 flat .. 1.4 big grin. */
	smile?: number;
	/** Squash and stretch of the whole figure, 1 = none. */
	squash?: number;
	/** Hand positions in body space; null leaves the arm out. */
	leftHand?: Vec3 | null;
	rightHand?: Vec3 | null;
	body?: boolean;
};

export const Clay: React.FC<{color: string; rough?: number}> = ({color, rough = 0.62}) => (
	<meshPhysicalMaterial color={color} roughness={rough} sheen={0.25} sheenRoughness={0.6} sheenColor={color} />
);

export const Ball: React.FC<{p: Vec3; s: Vec3; color: string; rough?: number; r?: Vec3}> = ({p, s, color, rough, r}) => (
	<mesh position={p} scale={s} rotation={r ?? [0, 0, 0]} castShadow receiveShadow>
		<sphereGeometry args={[1, 48, 36]} />
		<Clay color={color} rough={rough} />
	</mesh>
);

const FUR_MAT = new THREE.MeshPhysicalMaterial({color: FUR, roughness: 0.75, sheen: 0.3, sheenRoughness: 0.5, sheenColor: new THREE.Color('#D9772F')});

/** Clay tufts over an ellipsoid (the scalloped edge of the drawing, all the way round). `skip` leaves the face clear. */
export const Fur: React.FC<{c: Vec3; s: Vec3; n: number; size: number; skip?: (x: number, y: number, z: number) => boolean; mat?: THREE.Material}> = ({c, s, n, size, skip, mat = FUR_MAT}) => {
	const mesh = useMemo(() => {
		const geo = new THREE.SphereGeometry(1, 16, 12);
		const ms: THREE.Matrix4[] = [];
		for (let i = 0; i < n; i++) {
			const y = 1 - ((i + 0.5) * 2) / n;
			const rr = Math.sqrt(1 - y * y);
			const a = i * Math.PI * (3 - Math.sqrt(5));
			const [x, z] = [Math.cos(a) * rr, Math.sin(a) * rr];
			if (skip?.(x, y, z)) continue;
			const k = size * (0.86 + 0.28 * (((i * 7919) % 13) / 12));
			ms.push(new THREE.Matrix4().compose(new THREE.Vector3(c[0] + x * s[0], c[1] + y * s[1], c[2] + z * s[2]), new THREE.Quaternion(), new THREE.Vector3(k, k, k)));
		}
		const im = new THREE.InstancedMesh(geo, mat, ms.length);
		ms.forEach((m, i) => im.setMatrixAt(i, m));
		im.castShadow = true;
		im.receiveShadow = true;
		return im;
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [n, size]);
	return <primitive object={mesh} />;
};

const Tube: React.FC<{points: Vec3[]; r: number; color: string}> = ({points, r, color}) => {
	const key = JSON.stringify(points);
	const geo = useMemo(
		() => new THREE.TubeGeometry(new THREE.CatmullRomCurve3((JSON.parse(key) as Vec3[]).map((p) => new THREE.Vector3(...p))), 28, r, 14, false),
		[key, r],
	);
	return (
		<group>
			<mesh geometry={geo} castShadow receiveShadow>
				<Clay color={color} />
			</mesh>
			{[points[0], points[points.length - 1]].map((p, i) => (
				<Ball key={i} p={p} s={[r, r, r]} color={color} />
			))}
		</group>
	);
};

/** Tufts spiralling along the arm, same clay as the head. */
const ArmFur: React.FC<{points: Vec3[]}> = ({points}) => {
	const key = JSON.stringify(points);
	const mesh = useMemo(() => {
		const curve = new THREE.CatmullRomCurve3((JSON.parse(key) as Vec3[]).map((p) => new THREE.Vector3(...p)));
		const [rings, per] = [15, 8];
		const im = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 14, 10), FUR_MAT, rings * per);
		const frames = curve.computeFrenetFrames(rings - 1, false);
		for (let i = 0; i < rings; i++) {
			const o = curve.getPointAt(i / (rings - 1));
			for (let j = 0; j < per; j++) {
				const a = ((j + (i % 2) / 2) / per) * Math.PI * 2;
				const v = o.clone().addScaledVector(frames.normals[i], Math.cos(a) * 0.25).addScaledVector(frames.binormals[i], Math.sin(a) * 0.25);
				im.setMatrixAt(i * per + j, new THREE.Matrix4().compose(v, new THREE.Quaternion(), new THREE.Vector3(0.135, 0.135, 0.135)));
			}
		}
		im.castShadow = true;
		im.receiveShadow = true;
		return im;
	}, [key]);
	return <primitive object={mesh} />;
};

const Arm: React.FC<{side: 1 | -1; hand: Vec3}> = ({side, hand}) => {
	const sh: Vec3 = [side * 0.98, -1.95, 0];
	const mid: Vec3 = [(sh[0] + hand[0]) / 2 + side * 0.55, (sh[1] + hand[1]) / 2 - 0.35, (sh[2] + hand[2]) / 2 + 0.1];
	// The sleeve stops at the wrist, short of the palm.
	const dir = new THREE.Vector3(hand[0] - mid[0], hand[1] - mid[1], hand[2] - mid[2]).normalize().multiplyScalar(0.36);
	const wrist: Vec3 = [hand[0] - dir.x, hand[1] - dir.y, hand[2] - dir.z - 0.12];
	return (
		<group>
			<Tube points={[sh, mid, wrist]} r={0.27} color={FUR} />
			<ArmFur points={[sh, mid, wrist]} />
			<group position={hand}>
				<Ball p={[0, 0.04, 0.04]} s={[0.36, 0.34, 0.26]} color={FACE} />
				{[-0.24, -0.08, 0.08, 0.24].map((x, i) => (
					<Ball key={x} p={[x, 0.36 - Math.abs(x) * 0.25, 0.1]} s={[0.095, 0.21, 0.11]} r={[0.25, 0, -x * 0.9]} color={FACE} />
				))}
				<Ball p={[-side * 0.36, 0.08, 0.12]} s={[0.1, 0.19, 0.11]} r={[0, 0, side * 0.9]} color={FACE} />
			</group>
		</group>
	);
};

const Eye: React.FC<{x: number; pose: MonkeyPose}> = ({x, pose}) => {
	const open = Math.max(0.06, pose.eyeOpen ?? 1);
	const k = 0.175 * (pose.eyeSize ?? 1);
	return (
		<group position={[x + (pose.gazeX ?? 0) * 0.075, 0.17 + (pose.gazeY ?? 0) * 0.07, 1.31]} scale={[1, open, 1]}>
			<mesh scale={[k, k, k * 0.7]} castShadow>
				<sphereGeometry args={[1, 40, 30]} />
				<meshPhysicalMaterial color={DARK} roughness={0.12} clearcoat={1} clearcoatRoughness={0.05} />
			</mesh>
			<mesh position={[k * 0.35, k * 0.4, k * 0.62]} scale={k * 0.31}>
				<sphereGeometry args={[1, 20, 16]} />
				<meshBasicMaterial color="#FFFFFF" />
			</mesh>
		</group>
	);
};

const Mouth: React.FC<{open: number; smile: number}> = ({open, smile}) => {
	const w = 0.27 * smile;
	const line = useMemo(() => {
		const sag = 0.12 * smile;
		const pts = Array.from({length: 13}, (_, i) => {
			const t = i / 6 - 1;
			return new THREE.Vector3(t * w, sag * t * t, -0.16 * t * t);
		});
		return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 24, 0.03, 10, false);
	}, [w, smile]);
	if (open < 0.08)
		return (
			<mesh geometry={line} position={[0, -0.86, 1.71]} rotation={[0.28, 0, 0]}>
				<Clay color={MOUTH} />
			</mesh>
		);
	const h = 0.05 + 0.2 * open;
	return (
		<group position={[0, -0.84 - h * 0.35, 1.645]} rotation={[0.3, 0, 0]}>
			<mesh scale={[0.2 + 0.07 * smile, h, 0.075]}>
				<sphereGeometry args={[1, 36, 24]} />
				<meshStandardMaterial color="#4A160C" roughness={0.6} />
			</mesh>
			<mesh position={[0, -h * 0.5, 0.032]} scale={[0.15, h * 0.42, 0.055]}>
				<sphereGeometry args={[1, 28, 20]} />
				<Clay color={TONGUE} rough={0.4} />
			</mesh>
		</group>
	);
};

export const Monkey3D: React.FC<{pose?: MonkeyPose; position?: Vec3; scale?: number; rotation?: Vec3}> = ({pose = {}, position = [0, 0, 0], scale = 1, rotation = [0, 0, 0]}) => {
	const q = pose.squash ?? 1;
	const wide = 1 / Math.sqrt(q);
	return (
		<group position={position} rotation={rotation} scale={[scale * wide, scale * q, scale * wide]}>
			{pose.body !== false && (
				<group>
					<Ball p={[0, -2.75, -0.1]} s={[1.12, 1.28, 0.92]} color={FUR} />
					<Fur c={[0, -2.75, -0.1]} s={[1.12, 1.28, 0.92]} n={620} size={0.125} skip={(x, y, z) => z > 0.4 && (x / 0.66) ** 2 + ((y + 0.12) / 0.74) ** 2 < 1} />
					<Ball p={[0, -2.9, 0.2]} s={[0.78, 0.98, 0.74]} color={FACE} />
					{pose.leftHand && <Arm side={-1} hand={pose.leftHand} />}
					{pose.rightHand && <Arm side={1} hand={pose.rightHand} />}
				</group>
			)}
			<group rotation={[pose.pitch ?? 0, pose.yaw ?? 0, pose.roll ?? 0]}>
				<Ball p={[0, 0, 0]} s={[1.13, 1.38, 1.02]} color={FUR} />
				<Fur c={[0, 0, 0]} s={[1.13, 1.38, 1.02]} n={900} size={0.112} skip={(x, y, z) => z > 0.3 && (x / 0.76) ** 2 + ((y + 0.1) / 0.8) ** 2 < 1} />
				{[-1, 1].map((s) => (
					<group key={s}>
						<Ball p={[s * 1.24, 0.06, -0.05]} s={[0.2, 0.3, 0.13]} color={FACE} />
						<Ball p={[s * 1.27, 0.06, 0.05]} s={[0.11, 0.18, 0.08]} color={PATCH} />
					</group>
				))}
				<Ball p={[0, -0.13, 0.52]} s={[0.86, 1.04, 0.72]} color={FACE} />
				<Ball p={[-0.35, 0.18, 0.98]} s={[0.32, 0.32, 0.27]} color={PATCH} />
				<Ball p={[0.35, 0.18, 0.98]} s={[0.32, 0.32, 0.27]} color={PATCH} />
				<Eye x={-0.33} pose={pose} />
				<Eye x={0.33} pose={pose} />
				{[-1, 1].map((s) => (
					<Ball
						key={s}
						p={[s * 0.36, 0.6 + (pose.brow ?? 0) * 0.13, 1.09]}
						s={[0.19, 0.05, 0.07]}
						r={[-0.35, s * 0.25, s * (0.1 - (pose.browTilt ?? 0) * 0.45)]}
						color="#8C3D12"
					/>
				))}
				<Ball p={[0, -0.62, 1.12]} s={[0.66, 0.45, 0.6]} color={MUZZLE} />
				{[-1, 1].map((s) => (
					<Ball key={s} p={[s * 0.115, -0.44, 1.655]} s={[0.055, 0.042, 0.035]} color={DARK} />
				))}
				<Mouth open={pose.mouth ?? 0} smile={pose.smile ?? 1} />
			</group>
		</group>
	);
};
