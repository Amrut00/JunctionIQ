import { Application, Container, Graphics } from "pixi.js";
import type { Static, Frame } from "../types.ts";
import { routes, Timeline } from "../motion.ts";
import { Camera } from "./camera.ts";
import { Signals } from "./signals.ts";
import { Fleet } from "./vehicles.ts";

import type { Picked } from "../insights/data.ts";
import { world as toWorld, inside, pickLane } from "./selection.ts";

import { drawLayers } from "./layers.ts";
import type { Analytics } from "../types.ts";
export class Scene {
	layers = new Set<string>();
	stats?: Analytics;
	workspace?: (tab: string) => void;
	selection?: Picked;
	onSelect?: (v: Picked) => void;
	highlight(v?: Picked) {
		this.selection = v;
		this.camera.dirty = true;
	}
	camera = new Camera();
	timeline = new Timeline();
	source?: Static;
	frame?: Frame;
	report?: (f: Frame) => void;
	reset(source?: Static) {
		this.stats = undefined;
		this.selection = undefined;
		this.source = source;
		this.timeline.frames = [];
		this.frame = undefined;
	}
	async mount(host: HTMLDivElement) {
		const { scenery } = await import("./roads.ts");
		this.frame = undefined;
		const app = new Application();
		const resolution = Math.min(devicePixelRatio, 2);
		await app.init({
			autoStart: false,
			backgroundAlpha: 0,
			preference: ["webgl", "canvas"],
			resolution,
			autoDensity: true,
		});
		const bg = document.createElement("canvas"),
			ctx = bg.getContext("2d");
		if (!ctx) throw Error("No canvas context");
		const world = new Container(),
			layer = new Container(),
			signals = new Signals(),
			fleet = new Fleet(),
			roads = scenery();
		app.stage.addChild(world);
		const underlay = new Graphics(),
			overlay = new Graphics();
		world.addChild(underlay, layer, overlay);
		const diagnostics = document.createElement("canvas"),
			ink = diagnostics.getContext("2d");
		diagnostics.style.pointerEvents = "none";
		host.append(bg, diagnostics, app.canvas);
		const camera = this.camera,
			unbind = camera.bind(app.canvas);
		let paths: ReturnType<typeof routes>,
			scene: Static | undefined,
			raf = 0,
			reported = 0;
		let down = [0, 0];
		const pointer = new AbortController();
		app.canvas.addEventListener(
			"pointerdown",
			(e: PointerEvent) => {
				down = [e.clientX, e.clientY];
			},
			{ signal: pointer.signal },
		);
		app.canvas.addEventListener(
			"pointerup",
			(e: PointerEvent) => {
				if (!scene || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4)
					return;
				const rect = app.canvas.getBoundingClientRect();
				const p = toWorld(camera, e.clientX - rect.left, e.clientY - rect.top);
				for (const [vehicle, s] of fleet.active)
					if (inside(p, s, 2 / camera.scale)) {
						this.onSelect?.({ vehicle });
						return;
					}
				const chosen = pickLane(p, scene.geometry, e.shiftKey);
				if (chosen) this.onSelect?.(chosen);
			},
			{ signal: pointer.signal },
		);
		const resize = (preserve = false) => {
			const w = host.clientWidth,
				h = host.clientHeight;
			if (!w || !h || !scene) return;
			camera.resize(w, h, scene.geometry, preserve);
			diagnostics.width = w;
			diagnostics.height = h;
			bg.width = w * resolution;
			bg.height = h * resolution;
			app.renderer.resize(w, h);
		};
		const observer = new ResizeObserver(() => resize(true));
		observer.observe(host);
		let lastDraw = 0,
			painted = false,
			lastStats: Analytics | undefined;
		const tick = (now: number) => {
			raf = requestAnimationFrame(tick);
			if (scene !== this.source) {
				scene = this.source;
				fleet.clear();
				signals.clear();
				underlay.clear();
				overlay.clear();
				if (!scene) {
					ink?.clearRect(0, 0, camera.w, camera.h);
					ctx.resetTransform();
					ctx.clearRect(0, 0, bg.width, bg.height);
					app.render();
					return;
				}
				paths = routes(scene.geometry);
				signals.init(world, scene);
				resize();
			}
			const sample = this.timeline.sample(now);
			if (!scene || !sample || !camera.w) return;
			const { a, b, t } = sample;
			if (
				!camera.dirty &&
				(!this.layers.size || lastStats === this.stats) &&
				((this.frame === b && t === 1) ||
					(a.state === "running" && now - lastDraw < 1000 / 65))
			)
				return;
			lastDraw = now;
			if (camera.dirty) {
				world.position.set(camera.x, camera.y);
				world.scale.set(camera.scale);
				roads(
					ctx,
					scene.geometry,
					camera.scale * resolution,
					camera.x * resolution,
					camera.y * resolution,
				);
				underlay.clear();
				const pick = this.selection;
				if (pick?.lane || pick?.approach) {
					for (const [id, lane] of Object.entries(scene.geometry.lanes)) {
						if (
							pick.lane
								? id !== pick.lane
								: !id.startsWith(`${pick.approach}_in_`)
						)
							continue;
						underlay
							.poly(
								[
									...lane.boundaries[0],
									...lane.boundaries[1].slice().reverse(),
								].flatMap(([x, y]) => [x, -y]),
							)
							.fill({ color: 0x31ffbb, alpha: 0.27 });
					}
				}
				camera.dirty = false;
			}
			if (ink && (painted || this.layers.size)) {
				ink.clearRect(0, 0, camera.w, camera.h);
				painted = this.layers.size > 0;
				lastStats = this.stats;
				const v = a.vehicles.find((v) => v.id === this.selection?.vehicle);
				if (painted)
					drawLayers(
						ink,
						camera,
						scene.geometry,
						a,
						this.stats,
						this.layers,
						v ? paths.get(`${v.approach}_in_${v.movement}`) : undefined,
					);
			}
			fleet.draw(layer, a, b, t, paths);
			overlay.clear();
			const pick = this.selection;
			if (pick)
				for (const v of a.vehicles) {
					if (
						pick.vehicle
							? v.id !== pick.vehicle
							: (pick.approach && v.approach !== pick.approach) ||
								(pick.lane && v.lane !== pick.lane) ||
								(pick.type && v.type !== pick.type) ||
								(pick.movement && v.movement !== pick.movement)
					)
						continue;
					const s = fleet.active.get(v.id);
					if (s)
						overlay
							.circle(
								s.x - (Math.sin(s.rotation) * s.height) / 2,
								s.y + (Math.cos(s.rotation) * s.height) / 2,
								Math.max(s.height * 0.57, 7 / camera.scale),
							)
							.stroke({ color: 0x45ffbd, width: 2 / camera.scale });
				}
			signals.draw(a);
			app.render();
			const changed =
				this.frame?.signal.stage !== a.signal.stage ||
				this.frame?.state !== a.state;
			this.frame = a;
			if (changed || a.state !== "running" || now - reported >= 90) {
				reported = now;
				this.report?.(a);
			}
		};
		raf = requestAnimationFrame(tick);
		return () => {
			cancelAnimationFrame(raf);
			observer.disconnect();
			pointer.abort();
			unbind();
			fleet.destroy();
			signals.destroy();
			diagnostics.remove();
			bg.remove();
			app.destroy(true, { children: true });
		};
	}
}
