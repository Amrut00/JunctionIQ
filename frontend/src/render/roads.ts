import type { Geometry, Point, Turn } from "../types.ts";
import { environment, noise, surface } from "./environment.ts";
import { project } from "../motion.ts";

type Ctx = CanvasRenderingContext2D;
function poly(points: Point[]) {
	const p = new Path2D();
	for (const pt of points) p.lineTo(...project(pt));
	return p;
}

// Continue each straight mouth of the SUMO junction along its two outer kerbs.
function outline(g: Geometry) {
	const shape = g.junctions.center;
	const points: Point[] = [];
	const edges = Object.values(g.road_boundaries).map((r) => r[0]);
	const outer = (p: Point) =>
		edges
			.find((e) => e.some((q) => q[0] === p[0] && q[1] === p[1]))
			?.find((q) => q[0] !== p[0] || q[1] !== p[1]);
	shape.forEach((p, i) => {
		points.push(p);
		const a = outer(p),
			b = outer(shape[(i + 1) % shape.length]);
		if (a && b) points.push(a, b);
	});
	const path = poly(points);
	path.closePath();
	return path;
}
function arrow(c: Ctx, turn: Turn) {
	const p = new Path2D();
	p.moveTo(0, 1.3);
	let x = 0,
		y = -1,
		rotation = 0;
	if (turn === "straight") p.lineTo(0, y);
	else if (turn === "uturn") {
		p.lineTo(0, -0.4);
		p.bezierCurveTo(0, -1.55, 1.1, -1.55, 1.1, -0.4);
		x = 1.1;
		y = -0.4;
		rotation = Math.PI;
	} else {
		const d = turn === "left" ? -1 : 1;
		p.lineTo(0, -0.2);
		p.quadraticCurveTo(0, -0.73, d * 0.52, -0.73);
		x = d * 0.56;
		y = -0.73;
		rotation = (d * Math.PI) / 2;
	}
	c.lineWidth = 0.22;
	c.strokeStyle = "#e4e4e2";
	c.stroke(p);
	c.save();
	c.translate(x, y);
	c.rotate(rotation);
	c.fillStyle = "#e4e4e2";
	c.beginPath();
	c.moveTo(0, -0.62);
	c.lineTo(-0.49, 0.17);
	c.lineTo(0.49, 0.17);
	c.fill();
	c.restore();
}

export function scenery() {
	const urban = environment(),
		asphalt = noise(384, "#383b43", 27),
		tile = noise(40, "#938b85", 17);
	const slab = surface(40);
	slab.drawImage(tile, 0, 0);
	slab.strokeStyle = "#665f5d";
	slab.lineWidth = 2;
	slab.strokeRect(0, 0, 40, 40);
	return (c: Ctx, g: Geometry, scale: number, ox: number, oy: number) => {
		const [x0, y0, x1, y1] = g.bounds,
			cx = (x0 + x1) / 2,
			cy = -(y0 + y1) / 2;
		const view = [
			-ox / scale - cx,
			-oy / scale - cy,
			(c.canvas.width - ox) / scale - cx,
			(c.canvas.height - oy) / scale - cy,
		];
		c.setTransform(scale, 0, 0, scale, ox, oy);
		c.fillStyle = "#272a2e";
		c.fillRect(x0 - 1000, -y1 - 1000, x1 - x0 + 2000, y1 - y0 + 2000);
		const road = outline(g);
		function stroke(
			p: Path2D,
			width: number,
			color: string | CanvasPattern,
			dash: number[] = [],
		) {
			c.strokeStyle = color;
			c.lineWidth = width;
			c.setLineDash(dash);
			c.stroke(p);
			c.setLineDash([]);
		}
		function pattern(image: HTMLCanvasElement, factor: number) {
			const p = c.createPattern(image, "repeat");
			if (!p) throw Error("Missing texture");
			p.setTransform(new DOMMatrix().scale(factor));
			return p;
		}
		c.lineJoin = "round";
		stroke(road, 12, "#212327");
		stroke(road, 11.7, pattern(slab.canvas, 0.025));
		stroke(road, 7.6, "#37363777");
		stroke(road, 7.45, pattern(slab.canvas, 0.025));
		c.save();
		c.translate(cx, cy);
		const edge = Object.keys(g.stop_segments)
			.filter((id) => id.startsWith("north"))
			.reduce((n, id) => n + g.lanes[id].width, 0);
		urban(c, edge, (x1 - x0) / 2, view, scale);
		c.restore();
		stroke(road, 1, "#111318");
		stroke(road, 0.78, "#f5b941", [1.15, 1.1]);
		c.fillStyle = pattern(asphalt, 0.066);
		c.fill(road);
		stroke(road, 0.12, "#dcd9ce");
		const turns = new Map(g.movements.map((m) => [m.id, m.turn]));
		for (const [id, lane] of Object.entries(g.lanes)) {
			if (id.startsWith(":")) continue;
			const [a, b] = lane.shape.map(project);
			const dir = Math.atan2(b[1] - a[1], b[0] - a[0]) + Math.PI / 2;
			c.save();
			c.translate(...b);
			c.rotate(dir);
			const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
			c.fillStyle = "#090c1319";
			for (const x of [-0.93, 0.57]) c.fillRect(x, 0, 0.38, length);
			if (id.endsWith("_2")) {
				c.fillStyle = "#efb945";
				c.fillRect(lane.width / 2 - 0.34, 0, 0.21, length);
			}
			for (const d of [3.5, 26, 60, 110, 180, 240]) {
				for (const key of lane.permitted) {
					const turn = turns.get(key);
					if (!turn) continue;
					c.save();
					c.translate(0, d + (turn === "uturn" ? 3.7 : 0));
					arrow(c, turn);
					c.restore();
				}
			}
			c.restore();
			if (!id.endsWith("_2"))
				stroke(poly(lane.boundaries[1]), 0.17, "#ededeb", [2.1, 1.65]);
			if (g.stop_segments[id])
				stroke(poly(g.stop_segments[id]), 0.38, "#eeeeec");
		}
	};
}
