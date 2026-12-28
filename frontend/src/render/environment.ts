type Ctx = CanvasRenderingContext2D;
export function random(seed: number) {
	let n = seed;
	return () => {
		n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
		return n / 4294967296;
	};
}
export function surface(w: number, h = w) {
	const canvas = document.createElement("canvas");
	canvas.width = w;
	canvas.height = h;
	const ctx = canvas.getContext("2d");
	if (!ctx) throw Error("2D textures are unavailable");
	return ctx;
}
export function noise(size: number, base: string, amount: number) {
	const c = surface(size),
		rng = random(74);
	c.fillStyle = base;
	c.fillRect(0, 0, size, size);
	const img = c.getImageData(0, 0, size, size);
	for (let k = 0; k < img.data.length; k += 4) {
		const variation = (rng() - 0.5) * amount;
		for (let i = 0; i < 3; i++) img.data[k + i] += variation;
	}
	c.putImageData(img, 0, 0);
	return c.canvas;
}

function crown(seed: number) {
	const c = surface(220),
		rng = random(seed * 1741);
	const hue = seed === 8 ? 337 : 71 + rng() * 38;
	for (let i = 0; i < 80; i++) {
		const a = rng() * Math.PI * 2,
			r = Math.sqrt(rng()) * 79;
		const x = 110 + Math.sin(a) * r,
			y = 110 + Math.cos(a) * r;
		const light = 10 + (220 - x - y) / 13 + rng() * 13;
		c.fillStyle = "rgba(6,17,9,.58)";
		c.beginPath();
		c.arc(x + 4, y + 6, 21, 0, 7);
		c.fill();
		for (let j = 0; j < 130; j++) {
			const theta = rng() * 6.28,
				l = Math.sqrt(rng()) * 20;
			const u = Math.cos(theta) * l,
				v = Math.sin(theta) * l;
			c.fillStyle =
				"hsl(" +
				(hue + rng() * 16 - 10) +
				" " +
				(32 + rng() * 40) +
				"% " +
				Math.max(5, light - (u + v) * 0.62 + rng() * 19) +
				"%)";
			c.beginPath();
			c.ellipse(x + u, y + v, 1 + rng() * 3, 1 + rng() * 2, theta, 0, 7);
			c.fill();
		}
	}
	return c.canvas;
}

export function environment() {
	const trees = Array.from({ length: 9 }, (_, i) => crown(i));
	const shadow = surface(160);
	const shade = shadow.createRadialGradient(80, 80, 0, 80, 80, 80);
	shade.addColorStop(0, "#050912eb");
	shade.addColorStop(0.62, "#050912a6");
	shade.addColorStop(1, "#05091200");
	shadow.fillStyle = shade;
	shadow.fillRect(0, 0, 160, 160);
	const roofs = ["#595961", "#777272", "#44454c", "#696569"].map((x) =>
		noise(256, x, 22),
	);
	return (
		c: Ctx,
		edge: number,
		extent: number,
		view: number[],
		scale: number,
	) => {
		const rng = random(541);
		function visible(x: number, y: number, r: number) {
			return (
				x + r > view[0] && x - r < view[2] && y + r > view[1] && y - r < view[3]
			);
		}
		function tree(x: number, y: number, r: number, id: number) {
			if (r * scale < 2 || !visible(x, y, r * 2)) return;
			c.drawImage(
				shadow.canvas,
				x - r * 0.94,
				y - r * 0.82,
				r * 2.65,
				r * 2.65,
			);
			c.drawImage(trees[id], x - r, y - r, r * 2, r * 2);
		}
		function roof(x: number, y: number, w: number, h: number, id: number) {
			if (!visible(x + w / 2, y + h / 2, Math.max(w, h))) return;
			c.fillStyle = "#070910ab";
			c.fillRect(x + 0.6, y + 0.8, w + 0.48, h + 0.35);
			if (w > 6) {
				c.fillStyle = "#272830";
				c.fillRect(x + 0.36, y + 0.53, w, h + 0.33);
				c.fillStyle = "#13171d";
				for (let i = 1; i < w - 1; i += 1.8)
					c.fillRect(x + i, y + h, 0.92, 0.54);
				for (let i = 1; i < h - 1; i += 2) c.fillRect(x + w, y + i, 0.3, 1);
			}
			c.fillStyle = "#292b32";
			c.fillRect(x, y, w + 0.25, h + 0.35);
			c.drawImage(roofs[id], x, y, w, h);
			c.strokeStyle = "#15151c45";
			c.lineWidth = 0.06;
			c.beginPath();
			for (let a = 2; a < w; a += 2) {
				c.moveTo(x + a, y);
				c.lineTo(x + a, y + h);
			}
			for (let a = 2; a < h; a += 2) {
				c.moveTo(x, y + a);
				c.lineTo(x + w, y + a);
			}
			c.stroke();
			c.strokeStyle = "#12151e88";
			c.lineWidth = 0.46;
			c.strokeRect(x + 0.45, y + 0.5, w - 0.6, h - 0.7);
			c.strokeStyle = "#999492";
			c.lineWidth = 0.19;
			c.strokeRect(x, y, w, h);
			if (w > 6) {
				roof(
					x + w * (0.04 + 0.18 * id),
					y + h * (0.55 - 0.12 * id),
					w * 0.2,
					h * (0.16 + id * 0.05),
					(id + 1) % 4,
				);
				c.fillStyle = "#2e3034";
				c.fillRect(x + w * 0.76, y + h * 0.62, 1.5, 1.5);
				c.fillStyle = "#9d9c98";
				c.fillRect(x + w * 0.76 - 0.2, y + h * 0.62 - 0.2, 1.35, 1.35);
				c.fillStyle = "#47494a";
				c.beginPath();
				c.arc(x + w * 0.76 + 0.48, y + h * 0.62 + 0.48, 0.5, 0, 7);
				c.fill();
			}
		}
		for (const sx of [-1, 1])
			for (const sy of [-1, 1]) {
				for (let i = edge + 7; i < extent; i += 19)
					for (let j = edge + 7; j < extent; j += 21) {
						const w = 14 + rng() * 6,
							h = 15 + rng() * 6;
						const x = sx * i - (sx < 0 ? w : 0),
							y = sy * j - (sy < 0 ? h : 0);
						roof(x, y, w, h, Math.floor(rng() * 4));
						if (rng() > 0.23)
							roof(
								x + w * 0.48,
								y + h * 0.5,
								w * 0.55,
								h * 0.43,
								Math.floor(rng() * 4),
							);

						tree(
							sx * (i - 1),
							sy * (j - 1),
							2 + rng() * 3,
							Math.floor(rng() * 8),
						);
					}
				for (let i = edge + 5; i < extent; i += 3 + rng() * 5) {
					for (const axis of [0, 1]) {
						const a = edge + 4.5 + rng() * 2.8;
						const radius = 1.8 + rng() * 3.55;
						tree(
							sx * (axis ? a : i),
							sy * (axis ? i : a),
							radius,
							Math.floor(rng() * 8),
						);
						const small = 0.65 + rng() * 1.04;

						tree(
							sx * (axis ? edge + 3 : i + 2),
							sy * (axis ? i + 2 : edge + 3),
							small,
							rng() > 0.91 ? 8 : Math.floor(rng() * 8),
						);
					}
				}
			}
	};
}
