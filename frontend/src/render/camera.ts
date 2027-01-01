import type { Geometry } from "../types.ts";
export type ViewAction = "in" | "out" | "reset" | "fit";
export class Camera {
	peer?: Camera;
	sync() {
		const other = this.peer;
		if (!other || !this.w || !other.w) return;
		other.scale = (this.scale * other.home) / this.home;
		other.x = other.w / 2 + ((this.x - this.w / 2) * other.scale) / this.scale;
		other.y = other.h / 2 + ((this.y - this.h / 2) * other.scale) / this.scale;
		other.dirty = true;
	}
	x = 0;
	y = 0;
	scale = 1;
	w = 0;
	h = 0;
	fitScale = 1;
	home = 1;
	cx = 0;
	cy = 0;
	dirty = true;
	resize(w: number, h: number, g: Geometry, preserve = false) {
		const focusX = (this.w / 2 - this.x) / this.scale;
		const focusY = (this.h / 2 - this.y) / this.scale;
		const zoom = this.scale / this.home;
		const fit = this.scale === this.fitScale;
		const restore = preserve && this.w > 0 && this.h > 0;
		const [a, b, c, d] = g.bounds;
		this.cx = (a + c) / 2;
		this.cy = -(b + d) / 2;
		this.fitScale = Math.min(w / (c - a), h / (d - b)) * 0.96;
		this.home = Math.min(w / 96, h / 78);
		this.w = w;
		this.h = h;
		if (restore) {
			this.scale = fit
				? this.fitScale
				: Math.max(this.fitScale, this.home * zoom);
			this.x = w / 2 - focusX * this.scale;
			this.y = h / 2 - focusY * this.scale;
			this.dirty = true;
		} else this.action("reset");
	}
	action(v: ViewAction) {
		if (v === "in" || v === "out") {
			this.zoom(v === "in" ? 1.25 : 0.8);
			return;
		}
		this.scale = v === "fit" ? this.fitScale : this.home;
		this.x = this.w / 2 - this.cx * this.scale;
		this.y = this.h / 2 - this.cy * this.scale;
		this.dirty = true;
	}
	zoom(f: number, x = this.w / 2, y = this.h / 2) {
		const next = Math.max(
			this.fitScale,
			Math.min(this.home * 4, this.scale * f),
		);
		this.x = x + ((this.x - x) * next) / this.scale;
		this.y = y + ((this.y - y) * next) / this.scale;
		this.scale = next;
		this.dirty = true;
	}
	bind(el: HTMLCanvasElement) {
		const abort = new AbortController(),
			opt = { signal: abort.signal };
		el.addEventListener(
			"wheel",
			(e) => {
				e.preventDefault();
				this.zoom(Math.exp(-e.deltaY * 0.0015), e.offsetX, e.offsetY);
				this.sync();
			},
			{ ...opt, passive: false },
		);
		el.addEventListener(
			"pointerdown",
			(e) => el.setPointerCapture(e.pointerId),
			opt,
		);
		el.addEventListener(
			"pointermove",
			(e) => {
				if (el.hasPointerCapture(e.pointerId)) {
					this.x += e.movementX;
					this.y += e.movementY;
					this.sync();
					this.dirty = true;
				}
			},
			opt,
		);
		return () => abort.abort();
	}
}
