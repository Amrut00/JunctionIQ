import { Application, Container } from "pixi.js";
import type { Static, Frame } from "../types.ts";
import { routes, Timeline } from "../motion.ts";
import { Camera } from "./camera.ts";
import { Signals } from "./signals.ts";
import { Fleet } from "./vehicles.ts";
import { scenery } from "./roads.ts";

export class Scene {
	camera = new Camera();
	timeline = new Timeline();
	source?: Static;
	frame?: Frame;
	report?: (f: Frame) => void;
	reset(source?: Static) {
		this.source = source;
		this.timeline.frames = [];
		this.frame = undefined;
	}
	async mount(host: HTMLDivElement) {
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
		world.addChild(layer);
		host.append(bg, app.canvas);
		const camera = this.camera,
			unbind = camera.bind(app.canvas);
		let paths: ReturnType<typeof routes>,
			scene: Static | undefined,
			raf = 0,
			reported = 0;
		const resize = () => {
			const w = host.clientWidth,
				h = host.clientHeight;
			if (!w || !h || !scene) return;
			camera.resize(w, h, scene.geometry);
			bg.width = w * resolution;
			bg.height = h * resolution;
			app.renderer.resize(w, h);
		};
		const observer = new ResizeObserver(resize);
		observer.observe(host);
		let lastDraw = 0;
		const tick = (now: number) => {
			raf = requestAnimationFrame(tick);
			if (scene !== this.source) {
				scene = this.source;
				fleet.clear();
				signals.clear();
				if (!scene) {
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
				camera.dirty = false;
			}
			fleet.draw(layer, a, b, t, paths);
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
			unbind();
			fleet.destroy();
			signals.destroy();
			bg.remove();
			app.destroy(true, { children: true });
		};
	}
}
