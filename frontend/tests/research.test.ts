import { test } from "node:test";
import assert from "node:assert/strict";
import {
	controllerInfo,
	delta,
	synchronized,
	readable,
} from "../src/research.ts";
import { csv } from "../src/insights/data.ts";
test("comparison exports retain identifiers and presentation metadata", () => {
	const options = {
		controllers: [
			{
				id: "native",
				name: "V1 — Fixed Timer",
				badges: ["Baseline"],
				description: "",
				live: true,
				supervised: false,
				config: {},
			},
		],
		scenarios: [],
		speeds: [],
	};
	const a = controllerInfo(options, "native");
	assert.equal(a.id, "native");
	assert.match(csv({ a }), /V1 — Fixed Timer/);
	assert.deepEqual(a.badges, ["Baseline"]);
	assert.equal(controllerInfo(options, "historic").name, "historic");
});
test("comparison requires both clocks and the next sequence", () => {
	assert.ok(synchronized(4, [2, 2], 4));
	assert.ok(!synchronized(4, [2, 2.5], 4));
	assert.ok(!synchronized(4, [2, 2], 5));
	assert.ok(!synchronized(4, [2], 4));
});
test("missing values, zero baselines and preferred directions remain distinct", () => {
	assert.equal(delta("pending", 0, 1).pct, null);
	assert.equal(delta("pending", 0, 1).better, false);
	assert.equal(delta("fairness_overrides", null, 1).change, null);
	assert.equal(delta("throughput_vph", 100, 105).better, true);
	assert.equal(delta("mean_inclusive_s", 4, 3).pct, -25);
	assert.equal(delta("crossed", 7, 7).better, null);
});
test("export includes controller identity and exact paired deltas", () => {
	const doc = {
		config: { a: "native", b: "adaptive" },
		metrics: { north: { crossed: delta("crossed", 10, 12) } },
	};
	const output = csv(JSON.parse(JSON.stringify(doc)));
	assert.match(output, /"config.b","adaptive"/);
	assert.match(output, /"metrics.north.crossed.pct","20"/);
	assert.equal(readable("REQUEST_WEST"), "Request west");
});
