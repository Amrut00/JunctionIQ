import { Sprite, Texture, type Container } from "pixi.js";
import type { Static, Side, Color, Frame } from "../types.ts";
import { surface } from "./environment.ts";

function lamp(on: Color) {
	const c = surface(120, 200);
	c.fillStyle = "#151b20";
	c.fillRect(52, 138, 16, 54);
	c.fillStyle = "#171b21";
	c.strokeStyle = "#82858a";
	c.lineWidth = 2;
	c.beginPath();
	c.roundRect(25, 15, 70, 148, 14);
	c.fill();
	c.stroke();
	const colors = { red: "#ff4139", yellow: "#ffd747", green: "#14f864" };
	let y = 43;
	for (const [name, paint] of Object.entries(colors)) {
		c.fillStyle = "#090b0e";
		c.beginPath();
		c.arc(60, y, 22, 0, 7);
		c.fill();
		if (name === on) {
			c.shadowColor = paint;
			c.shadowBlur = 20;
		}
		c.fillStyle = name === on ? paint : "#30363a";
		c.beginPath();
		c.arc(60, y, 18, 0, 7);
		c.fill();
		if (name === on) {
			c.fillStyle = "#fffc";
			c.beginPath();
			c.arc(56, y - 4, 9, 0, 7);
			c.fill();
		}
		c.shadowBlur = 0;
		y += 46;
	}
	const texture = Texture.from(c.canvas);
	texture.source.autoGenerateMipmaps = true;
	return texture;
}
export class Signals {
	lights = new Map<Side, Sprite>();
	textures = { red: lamp("red"), yellow: lamp("yellow"), green: lamp("green") };
	init(layer: Container, scene: Static) {
		this.clear();
		for (const m of scene.geometry.movements) {
			const side = m.from.split("_")[0] as Side;
			if (this.lights.has(side) || !m.linkIndex) continue;
			const [[x, y], [x2, y2]] = scene.signals[`${m.from}_0`];
			const s = new Sprite(this.textures.red);
			s.anchor.set(0.5, 0.5);
			s.width = 3.6;
			s.height = 6;
			s.position.set(x + (x - x2) * 0.52, -y - (y - y2) * 0.52);
			layer.addChild(s);
			this.lights.set(side, s);
		}
	}
	draw(f: Frame) {
		for (const [side, s] of this.lights)
			s.texture = this.textures[f.signal.colors[side]];
	}
	clear() {
		for (const s of this.lights.values()) s.destroy();
		this.lights.clear();
	}
	destroy() {
		this.clear();
		for (const t of Object.values(this.textures)) t.destroy(true);
	}
}
