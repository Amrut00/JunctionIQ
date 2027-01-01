import assert from "node:assert/strict";
import { test } from "node:test";
import { band } from "../src/render/layers.ts";
import { duration, fmt } from "../src/insights/format.ts";
import { csv, appendSeries } from "../src/insights/data.ts";
import { world, inside, pickLane } from "../src/render/selection.ts";
import { Camera } from "../src/render/camera.ts";
import type { Geometry } from "../src/types.ts";

test("vehicle hit testing respects camera, heading and bumper", () => {
	const camera = new Camera();
	camera.scale = 4;
	camera.x = -100;
	camera.y = 40;
	const p = world(camera, 20, 80);
	assert.deepEqual(p, [30, 10]);
	const pose = { x: 33, y: 10, rotation: Math.PI / 2, width: 2, height: 5 };
	assert.ok(inside(p, pose, 0));
	assert.ok(!inside([34, 10], pose, 0));
	assert.ok(!inside([30, 12], pose, 0));
	camera.zoom(1.3, 20, 80);
	assert.ok(inside(world(camera, 20, 80), pose, 0));
});
test("pick incoming lane or approach within bounds only", () => {
	const g = {
		stop_segments: { north_in_2: [] },
		lanes: {
			north_in_2: {
				shape: [
					[2, 100],
					[2, 10],
				],
				width: 3.5,
			},
		},
	} as unknown as Geometry;
	assert.deepEqual(pickLane([2, -30], g, false), {
		approach: "north",
		lane: "north_in_2",
	});
	assert.deepEqual(pickLane([2, -30], g, true), { approach: "north" });
	assert.equal(pickLane([2, 0], g, false), undefined);
});
test("history rejoin preserves half-second spikes, removes overlap and is bounded", () => {
	const points = Array.from({ length: 7201 }, (_, i) => ({
		stage: "all_red",
		time_s: i / 2,
		queue: i === 1001 ? 123 : 0,
	}));
	const merged = appendSeries(points.slice(0, 1200), points.slice(1198));
	assert.equal(merged.length, 7200);
	assert.equal(merged[1000].queue, 123);
	assert.equal(merged.at(-1)?.time_s, 3600);
});
test("CSV exports precise nested results, event rows, missing values and quotes", () => {
	const text = csv({
		summary: { mean: 1.23456, peak: 0 },
		events: [{ op: "inject", value: 10 }],
		unknown: null,
		quoted: 'a,"b"',
	});
	assert.ok(text.includes('"summary.mean","1.23456"'));
	assert.ok(text.includes('"events.0.value","10"'));
	assert.ok(text.includes('"summary.peak","0"'));
	assert.ok(text.includes('"unknown",""'));
	assert.ok(text.includes('"quoted","a,""b"""'));
});

test("simulation time, long waits and fixed occupancy bands", () => {
	assert.equal(duration(120.5), "02:00.5");
	assert.equal(fmt(431, " s"), "7m 11s");
	assert.equal(fmt(null), "—");
	assert.equal(band(0.39), band(0));
	assert.notEqual(band(0.4), band(0.39));
	assert.notEqual(band(0.75), band(0.74));
});

test("decision exports retain neural scores, mask and execution", () => {
	const report = {
		control: {
			decisions: [
				{
					requested: "HOLD",
					applied: "HOLD",
					policy: {
						logits: [1, -2, null],
						legal: [true, false],
						latency_us: 123,
					},
				},
			],
		},
	};
	const result = csv(JSON.parse(JSON.stringify(report)));
	for (const key of [
		"requested",
		"applied",
		"policy.logits.1",
		"policy.legal.1",
		"policy.latency_us",
	])
		assert.ok(result.includes(`control.decisions.0.${key}`));
});
