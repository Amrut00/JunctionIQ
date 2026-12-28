import { Sprite, Texture, type Container } from "pixi.js";
import type { Vehicle, Frame, Point } from "../types.ts";
import { between, radians } from "../motion.ts";
import { surface } from "./environment.ts";

const paint = [
	"#eff3f6",
	"#38b9cb",
	"#de6752",
	"#ebaf3b",
	"#a6b4c6",
	"#faf8f1",
	"#506893",
	"#bdc6cc",
	"#aa89d3",
];
function color(v: Vehicle) {
	let n = 0;
	for (const char of v.id) n = (Math.imul(n, 31) + char.charCodeAt(0)) >>> 0;
	return v.type === "auto"
		? "#f3bf26"
		: v.type === "bus"
			? "#f7bf36"
			: paint[n % paint.length];
}

function make(kind: Vehicle["type"], body: string) {
	const c = surface(100, 200);
	function box(
		x: number,
		y: number,
		w: number,
		h: number,
		r: number,
		fill: string | CanvasGradient,
	) {
		c.fillStyle = fill;
		c.beginPath();
		c.roundRect(x, y, w, h, r);
		c.fill();
	}
	const bike = kind === "motorcycle",
		large = kind === "bus" || kind === "truck";
	const tinted = "#1a2736";
	c.shadowColor = "#06090d";
	c.shadowBlur = 9;
	c.shadowOffsetX = 5;
	c.shadowOffsetY = 6;
	if (!bike) box(13, 14, 74, 176, 22, "#12171f");
	c.shadowColor = "transparent";
	if (!bike)
		for (const y of [32, 136])
			for (const x of [6, 82]) box(x, y, 12, 36, 5, "#151a20");
	if (bike) {
		box(35, 0, 30, 200, 14, "#0a1017");
		box(25, 22, 50, 149, 24, body);
		box(0, 47, 100, 10, 5, "#14181f");
		box(22, 63, 56, 90, 22, "#131c2d");
		box(9, 69, 82, 40, 16, "#b4c2cb");
		box(24, 48, 52, 51, 26, "#161e29");
		box(28, 49, 41, 35, 18, "#eef4fa");
		box(34, 5, 32, 10, 4, "#fff9d4");
	} else {
		box(10, 1, 80, 197, large ? 8 : 22, body);
		const shine = c.createLinearGradient(10, 0, 90, 0);
		for (const [stop, col] of [
			[0, "#0009"],
			[0.1, "#fff6"],
			[0.25, "#fff1"],
			[0.77, "#fff0"],
			[1, "#0008"],
		] as const)
			shine.addColorStop(stop, col);
		box(10, 1, 80, 197, large ? 8 : 22, shine);
		box(14, large ? 9 : 38, 72, large ? 170 : 122, 11, tinted);
		box(18, large ? 11 : 40, 64, 8, 4, "#8197aa");
		box(17, large ? 26 : 63, 66, large ? 143 : 79, 8, "#0006");
		box(
			20,
			large ? 24 : 60,
			60,
			large ? 143 : 78,
			8,
			kind === "auto" ? "#213a2e" : body,
		);
		box(20, large ? 24 : 60, 60, large ? 143 : 78, 8, shine);
		box(23, large ? 25 : 61, 54, 4, 2, "#ffffff80");
		if (!large) {
			box(21, 9, 58, 24, 10, "#fff2");
			box(23, 168, 54, 5, 2, "#0003");
			box(16, 85, 4, 5, 1, body);
			box(80, 85, 4, 5, 1, body);
		}
		for (const x of [14, 70]) {
			box(x, 6, 16, 7, 3, "#fff8ce");
			box(x, 186, 16, 7, 2, "#e23127");
			box(x === 14 ? 3 : 84, large ? 24 : 60, 13, 7, 2, body);
		}
		if (kind === "truck") {
			box(9, 56, 82, 138, 4, "#1c2531");
			box(10, 53, 80, 137, 4, "#c1cad3");
			for (let y = 61; y < 188; y += 8) box(15, y, 70, 2, 0, "#89939c");
		}
		if (kind === "bus")
			for (const y of [43, 125]) box(31, y, 38, 22, 3, "#0002");
	}
	const texture = Texture.from(c.canvas);
	texture.source.autoGenerateMipmaps = true;
	return texture;
}

export class Fleet {
	textures = new Map<string, Texture>();
	active = new Map<string, Sprite>();
	spare: Sprite[] = [];
	next = new Map<string, Vehicle>();
	last?: Frame;
	draw(
		layer: Container,
		a: Frame,
		b: Frame,
		t: number,
		paths: Map<string, Point[]>,
	) {
		if (this.last !== b) {
			this.next = new Map(b.vehicles.map((v) => [v.id, v]));
			this.last = b;
		}
		const seen = new Set<string>();
		for (const v of a.vehicles) {
			seen.add(v.id);
			let sprite = this.active.get(v.id);
			if (!sprite) {
				const body = color(v),
					key = v.type + body;
				let texture = this.textures.get(key);
				if (!texture) {
					texture = make(v.type, body);
					this.textures.set(key, texture);
				}
				sprite = this.spare.pop() ?? new Sprite();
				sprite.texture = texture;
				sprite.anchor.set(0.5, 0);
				sprite.width = v.width / (v.type === "motorcycle" ? 1 : 0.84);
				sprite.height = v.length;
				layer.addChild(sprite);
				this.active.set(v.id, sprite);
			}
			const next = this.next.get(v.id);
			const pose =
				next && a !== b
					? between(v, next, t, paths.get(`${v.approach}_in_${v.movement}`))
					: v;
			sprite.position.set(pose.x, -pose.y);
			sprite.rotation = radians(pose.heading);
		}
		for (const [id, s] of this.active)
			if (!seen.has(id)) {
				layer.removeChild(s);
				this.spare.push(s);
				this.active.delete(id);
			}
	}
	clear() {
		for (const sprite of [...this.active.values(), ...this.spare])
			sprite.destroy();
		this.active.clear();
		this.spare = [];
		this.last = undefined;
		this.next.clear();
	}
	destroy() {
		this.clear();
		for (const t of this.textures.values()) t.destroy(true);
	}
}
