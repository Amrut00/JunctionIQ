import type { Geometry, Side, Point } from "../types.ts";
import type { Picked } from "../insights/data.ts";
import type { Camera } from "./camera.ts";

export function world(camera: Camera, x: number, y: number): Point {
	return [(x - camera.x) / camera.scale, (y - camera.y) / camera.scale];
}
export function inside(
	[x, y]: Point,
	pose: {
		x: number;
		y: number;
		rotation: number;
		width: number;
		height: number;
	},
	pad: number,
) {
	const dx = x - pose.x,
		dy = y - pose.y,
		c = Math.cos(pose.rotation),
		s = Math.sin(pose.rotation);
	const depth = dy * c - dx * s;
	return (
		Math.abs(dx * c + dy * s) <= pose.width / 2 + pad &&
		depth >= -pad &&
		depth <= pose.height + pad
	);
}
export function pickLane(
	[x, y]: Point,
	g: Geometry,
	approachOnly: boolean,
): Picked | undefined {
	for (const id of Object.keys(g.stop_segments)) {
		const lane = g.lanes[id],
			[[ax, ay], [bx, by]] = lane.shape;
		const dx = bx - ax,
			dy = by - ay,
			len = Math.hypot(dx, dy);
		const d = ((x - ax) * dx + (-y - ay) * dy) / len;
		if (
			d >= 0 &&
			d <= len &&
			Math.abs((x - ax) * dy - (-y - ay) * dx) <= (lane.width * len) / 2
		) {
			const approach = id.split("_")[0] as Side;
			return approachOnly ? { approach } : { approach, lane: id };
		}
	}
}
