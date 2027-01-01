import { test } from "node:test";
import assert from "node:assert/strict";
import { project, radians, angle, between, Timeline } from "../src/motion.ts";
import {
	command,
	Cursor,
	metrics,
	playback,
	retryMs,
	subscribe,
} from "../src/protocol.ts";
import { Camera } from "../src/render/camera.ts";
import type { Frame, Packet, Vehicle } from "../src/types.ts";

test("north is up and front-bumper headings rotate clockwise", () => {
	assert.deepEqual(project([40, 23]), [40, -23]);
	assert.equal(radians(90), Math.PI / 2);
	assert.equal(radians(180), Math.PI);
	assert.equal(angle(350, 10, 0.5), 0);
	assert.equal(angle(10, 350, 0.5), 0);
});
test("wheel zoom preserves the point below the cursor", () => {
	const c = new Camera();
	c.zoom(2, 52, 64);
	assert.equal((52 - c.x) / c.scale, 52);
	assert.equal((64 - c.y) / c.scale, 64);
});
test("vehicle motion follows internal lane vertices on a bend", () => {
	const a = { x: 0, y: 0, heading: 0, lane: ":c", movement: "left" } as Vehicle;
	const b = { ...a, x: -4, y: 4, heading: 270 };
	assert.deepEqual(
		between(a, b, 0.5, [
			[0, 0],
			[0, 4],
			[-4, 4],
		]),
		{ x: 0, y: 4, heading: 315 },
	);
	assert.deepEqual(between(a, b, 0.5), { x: -2, y: 2, heading: 315 });
});
test("timeline throttles by speed, never extrapolates and clears on pause or reset", () => {
	const t = new Timeline();
	const frame = {
		time_s: 0,
		speed: 2,
		state: "running",
		generation: 1,
	} as Frame;
	t.push(frame, 0);
	t.push({ ...frame, time_s: 0.5 }, 250);
	assert.equal(t.sample(375)?.t, 0.5);
	assert.equal(t.sample(999)?.t, 1);
	for (let i = 2; i < 100; i++) t.push({ ...frame, time_s: i * 0.5 }, 250 * i);
	assert.ok(t.frames.length <= 6);
	t.push({ ...frame, state: "paused", time_s: 50 }, 25000);
	assert.equal(t.frames.length, 1);
	t.push({ ...frame, generation: 2 }, 25001);
	assert.equal(t.sample(25001)?.a.generation, 2);
});
test("reject stale generations, repeated sequence, and missing static frames", () => {
	const c = new Cursor();
	const message = {
		version: "2.1",
		generation: 2,
		seq: 4,
		kind: "static",
	} as Packet;
	assert.equal(c.accept(message), true);
	assert.equal(c.accept(message), false);
	assert.equal(c.accept({ ...message, seq: 5, generation: 1 }), false);
	assert.equal(
		c.accept({ ...message, seq: 6, generation: 3, kind: "frame" } as Packet),
		false,
	);
	assert.equal(c.accept({ ...message, seq: 7, generation: 3 }), true);
});
test("controls target current generation and state", () => {
	assert.equal(
		command(playback("running"), 7),
		"/simulation/pause?generation=7",
	);
	assert.equal(playback("paused"), "start");
	assert.equal(playback("finished"), "restart");
});
test("full approach queues sum to the intersection and preserve missing wait", () => {
	const m = metrics({
		intersection: { active: 12, queue: 8, crossed: 5, current_wait_s: null },
		approaches: {
			north: { queue: 5 },
			west: { queue: 0 },
			south: { queue: 1 },
			east: { queue: 2 },
		},
	});
	assert.deepEqual(m.queues, [5, 2, 1, 0]);
	assert.equal(
		m.queues.reduce((a, b) => a + b),
		m.queue,
	);
	assert.equal(m.current_wait_s, null);
});
test("reconnect starts a fresh cursor and unmount cancels retries", async () => {
	const sockets: WebSocket[] = [];
	let count = 0;
	const close = subscribe(
		"ws://localhost",
		() => count++,
		() => {},
		() => {},
		() => {
			const ws = { close() {} } as WebSocket;
			sockets.push(ws);
			return ws;
		},
	);
	const send = (ws: WebSocket) =>
		ws.onmessage?.(
			new MessageEvent("message", {
				data: JSON.stringify({
					kind: "static",
					version: "2.1",
					generation: 1,
					seq: 1,
				}),
			}),
		);
	send(sockets[0]);
	send(sockets[0]);
	sockets[0].onclose?.({} as CloseEvent);
	await new Promise((r) => setTimeout(r, 550));
	assert.equal(sockets.length, 2);
	send(sockets[1]);
	close();
	send(sockets[1]);
	assert.equal(count, 2);
	assert.equal(retryMs(100), 10000);
});

test("dock resize preserves the selected map center and relative zoom", () => {
	const c = new Camera();
	const g = { bounds: [-150, -150, 150, 150] } as Parameters<
		Camera["resize"]
	>[2];
	c.resize(1200, 780, g);
	c.zoom(2, 300, 195);
	const center = () => [
		(c.w / 2 - c.x) / c.scale,
		(c.h / 2 - c.y) / c.scale,
		c.scale / c.home,
	];
	const initial = center();
	c.resize(720, 780, g, true);
	assert.deepEqual(center(), initial);
	c.action("fit");
	c.resize(1200, 780, g, true);
	assert.equal(c.scale, c.fitScale);
});
