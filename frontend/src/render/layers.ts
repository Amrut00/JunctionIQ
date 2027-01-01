import type { Analytics, Frame, Geometry, Point } from "../types.ts";
import type { Camera } from "./camera.ts";

export const layers = [
	"Occupancy",
	"Lane identifiers",
	"Approach names",
	"Queue counts",
	"Vehicle IDs",
	"Wait seconds",
	"Selected path",
];
export function band(ratio: number) {
	return ratio >= 0.75 ? "#ff766f" : ratio >= 0.4 ? "#ffd15f" : "#32eda1";
}

export function drawLayers(
	ctx: CanvasRenderingContext2D,
	c: Camera,
	g: Geometry,
	frame: Frame,
	stats: Analytics | undefined,
	on: Set<string>,
	path?: Point[],
) {
	const k = c.scale;
	const project = ([x, y]: Point): Point => [c.x + x * k, c.y - y * k];
	function line(points: Point[]) {
		ctx.beginPath();
		for (const p of points) ctx.lineTo(...project(p));
	}
	// Reserve the signal heads and the map controls before laying out optional labels.
	const lamps = g.movements
		.filter((m) => m.linkIndex)
		.flatMap((m) => {
			const segment = g.stop_segments[`${m.from}_0`];
			if (!segment) return [];
			const [[x, y], [x2, y2]] = segment;
			return [project([x + (x - x2) * 0.52, y + (y - y2) * 0.52])];
		});
	const boxes: number[][] = [];
	ctx.font = "bold 12px sans-serif";
	ctx.textBaseline = "middle";
	function label(x: number, y: number, text: string, color = "#fff") {
		const w = ctx.measureText(text).width / 2 + 5;
		if (
			!text ||
			(y < 90 && (x - w < 360 || x + w > c.w - 100)) ||
			(y > c.h - 310 && x + w > c.w - 95) ||
			(on.has("Occupancy") && y > c.h - 100 && x - w < 520) ||
			lamps.some(
				([a, b]) => Math.abs(x - a) < w + 2 * k && Math.abs(y - b) < 10 + 3 * k,
			) ||
			x < w ||
			x > c.w - w ||
			y < 10 ||
			y > c.h - 10 ||
			boxes.some(([a, b, r]) => Math.abs(a - x) < w + r && Math.abs(b - y) < 20)
		)
			return;
		boxes.push([x, y, w]);
		ctx.fillStyle = "#0b121ef2";
		ctx.fillRect(x - w, y - 9, w * 2, 18);
		ctx.fillStyle = color;
		ctx.fillText(text, x - w + 5, y);
	}
	for (const [id, l] of Object.entries(stats?.lanes ?? {})) {
		const lane = g.lanes[id];
		if (!lane) continue;
		if (on.has("Occupancy")) {
			line([...lane.boundaries[0], ...lane.boundaries[1].slice().reverse()]);
			ctx.fillStyle = `${band(l.occupancy)}64`;
			ctx.fill();
		}
	}
	if (path && on.has("Selected path")) {
		line(path);
		ctx.strokeStyle = "#64dcff";
		ctx.lineWidth = 3;
		ctx.setLineDash([8, 6]);
		ctx.stroke();
		ctx.setLineDash([]);
	}
	const cx = c.x + c.cx * k,
		cy = c.y + c.cy * k;
	for (const [side, a] of Object.entries(stats?.approaches ?? {})) {
		const dx = side === "east" ? 1 : side === "west" ? -1 : 0,
			dy = side === "north" ? -1 : side === "south" ? 1 : 0;
		const offset = 13 * k + 60;
		const x = cx + dx * (17 * k + 30) - dy * offset,
			y = cy + dy * (17 * k + 30) + dx * offset;
		label(
			x,
			y,
			[
				on.has("Approach names") ? side.toUpperCase() : "",
				on.has("Queue counts") ? `Q ${a.queue}` : "",
			]
				.join(" ")
				.trim(),
		);
		if (on.has("Lane identifiers") || on.has("Occupancy")) {
			for (const i of [0, 1, 2]) {
				const id = `${side}_in_${i}`,
					ratio = stats?.lanes?.[id]?.occupancy;
				if (ratio == null) continue;
				label(
					x,
					y + (i + 1) * 20,
					(on.has("Lane identifiers") ? id : `L${i}`) +
						(on.has("Occupancy") ? ` ${Math.round(100 * ratio)}%` : ""),
					on.has("Occupancy") ? band(ratio) : "#fff",
				);
			}
		}
	}
	if (on.has("Vehicle IDs") || on.has("Wait seconds"))
		for (const v of frame.vehicles) {
			const [x, y] = project([v.x, v.y]);
			if (
				Math.max(Math.abs(x - cx), Math.abs(y - cy)) < 16 * k + 50 ||
				x < 0 ||
				x > c.w ||
				y < 0 ||
				y > c.h
			)
				continue;
			const vertical = Math.abs(y - cy) > Math.abs(x - cx);
			const px = vertical ? cx + Math.sign(x - cx) * (12 * k + 64) : x,
				py = vertical ? y : cy + Math.sign(y - cy) * (12 * k + 20);
			const text = [
				on.has("Vehicle IDs") ? v.id : "",
				on.has("Wait seconds") && v.wait_s ? `${v.wait_s}s` : "",
			]
				.join(" ")
				.trim();
			const size = boxes.length;
			label(px, py, text, v.wait_s > 60 ? "#ffcd60" : "#fff");
			if (boxes.length > size) {
				ctx.beginPath();
				ctx.moveTo(x, y);
				ctx.lineTo(px, py);
				ctx.strokeStyle = "#ffffff50";
				ctx.lineWidth = 1;
				ctx.stroke();
			}
		}
}
