import type { Frame, Geometry, Point, Vehicle } from "./types.ts";

// SUMO supplies the front bumper in metres, heading clockwise from north.
export const project = ([x, y]: Point): Point => [x, -y];
export const radians = (heading: number) => (heading * Math.PI) / 180;
export function angle(a: number, b: number, t: number) {
	return (a + (((b - a + 540) % 360) - 180) * t + 360) % 360;
}

export function routes(g: Geometry) {
	const paths = new Map<string, Point[]>();
	for (const m of g.movements) {
		const [from, to] = m.id.split("->");
		paths.set(
			`${m.from}_${m.turn}`,
			[from, ...m.internal, to].flatMap((id) => g.lanes[id].shape),
		);
	}
	return paths;
}

function closest(v: Vehicle, path: Point[]) {
	let best = Infinity,
		distance = 0,
		offset = 0;
	for (let i = 1; i < path.length; i++) {
		const [x, y] = path[i - 1],
			dx = path[i][0] - x,
			dy = path[i][1] - y;
		const length = Math.hypot(dx, dy);
		if (!length) continue;
		const u = Math.min(
			1,
			Math.max(0, ((v.x - x) * dx + (v.y - y) * dy) / (length * length)),
		);
		const d = (x + dx * u - v.x) ** 2 + (y + dy * u - v.y) ** 2;
		if (d < best) {
			best = d;
			distance = offset + length * u;
		}
		offset += length;
	}
	return distance;
}

export function between(a: Vehicle, b: Vehicle, t: number, path?: Point[]) {
	const heading = angle(a.heading, b.heading, t);
	if (
		path &&
		a.movement !== "straight" &&
		(a.lane !== b.lane || a.lane.startsWith(":")) &&
		t > 0 &&
		t < 1
	) {
		let d = closest(a, path) * (1 - t) + closest(b, path) * t;
		for (let i = 1; i < path.length; i++) {
			const [x, y] = path[i - 1],
				dx = path[i][0] - x,
				dy = path[i][1] - y,
				len = Math.hypot(dx, dy);
			if (len && d <= len)
				return { x: x + (dx * d) / len, y: y + (dy * d) / len, heading };
			d -= len;
		}
	}
	return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, heading };
}

export class Timeline {
	frames: Frame[] = [];
	anchor = 0;
	push(f: Frame, now: number) {
		const prev = this.frames.at(-1);
		if (
			!prev ||
			prev.generation !== f.generation ||
			f.state !== "running" ||
			prev.speed !== f.speed ||
			prev.time_s >= f.time_s
		)
			this.frames = [];
		// Smooth network jitter without moving the playhead beyond received data.
		if (prev && this.frames.length) {
			const due = this.anchor + ((f.time_s - prev.time_s) * 1000) / f.speed;
			const jitter = now - due;
			this.anchor =
				Math.abs(jitter) < 150 / f.speed ? due + jitter * 0.18 : now;
		} else this.anchor = now;
		this.frames.push(f);
		if (this.frames.length > 6) this.frames.shift();
	}
	sample(now: number) {
		const b = this.frames.at(-1);
		if (!b) return;
		const time = Math.min(
			b.time_s,
			b.time_s - 0.5 + ((now - this.anchor) * b.speed) / 1000,
		);
		if (time >= b.time_s) return { a: b, b, t: 1 };
		for (let i = this.frames.length - 1; i > 0; i--) {
			const from = this.frames[i - 1],
				to = this.frames[i];
			if (from.time_s <= time)
				return {
					a: from,
					b: to,
					t: (time - from.time_s) / (to.time_s - from.time_s),
				};
		}
		const first = this.frames[0];
		return { a: first, b: first, t: 1 };
	}
}
