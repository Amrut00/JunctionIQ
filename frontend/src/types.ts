export type Point = [number, number];
export const sides = ["north", "east", "south", "west"] as const;
export type Side = (typeof sides)[number];
export type Turn = "left" | "straight" | "right" | "uturn";
export interface Lane {
	shape: Point[];
	boundaries: Point[][];
	width: number;
	permitted: string[];
}
export interface Geometry {
	bounds: [number, number, number, number];
	lanes: Record<string, Lane>;
	junctions: Record<string, Point[]>;
	stop_segments: Record<string, Point[]>;
	road_boundaries: Record<string, Point[][]>;
	movements: {
		id: string;
		from: string;
		turn: Turn;
		internal: string[];
		linkIndex: string;
	}[];
}
export interface Vehicle {
	id: string;
	type: "car" | "motorcycle" | "auto" | "bus" | "truck";
	x: number;
	y: number;
	heading: number;
	length: number;
	width: number;
	lane: string;
	approach: Side;
	movement: Turn;
	halted: boolean;
	speed_mps: number;
	wait_s: number;
}
export type Color = "green" | "red" | "yellow";
export interface Status {
	controller: string;
	state: "paused" | "running" | "finished" | "stopped" | "error";
	time_s: number;
	duration: number;
	seed: number;
	scenario: string;
	network: "extended" | "legacy";
	speed: number;
	generation: number;
	error: string | null;
}
export interface Frame extends Status {
	frame: number;
	vehicles: Vehicle[];
	signal: { stage: string; colors: Record<Side, Color>; elapsed_s: number };
	remaining_s: number | null;
	timing?: {
		stage: string;
		mandatory: number;
		minimum: number;
		maximum: number;
		reserved: string | null;
		evaluation: number | null;
		competing: boolean;
		fault: string | null;
	} | null;
}
export interface Analytics {
	decisions?: Decisions;
	controller?: string;
	time_s?: number;
	peak?: number;
	maximum?: number;
	record_id?: string;
	warnings?: number;
	pending?: number;
	longest?: { id: string; seconds: number };
	lanes?: Record<string, { occupancy: number; queue: number }>;
	intersection: {
		active: number;
		queue: number;
		current_wait_s: number | null;
		crossed: number;
	};
	approaches: Record<Side, { queue: number }>;
}
export interface Static {
	geometry: Geometry;
	signals: Record<string, Point[]>;
	config: { name: string; seed: number; duration: number; network: string };
}
export type Packet = {
	version: string;
	generation: number;
	seq: number;
	time_s: number;
} & (
	| { kind: "static"; data: Static }
	| { kind: "frame"; data: Frame }
	| { kind: "analytics"; data: Analytics }
	| { kind: "status"; data: Status }
);
export type Action =
	| "reset"
	| "step"
	| "start"
	| "pause"
	| "resume"
	| "speed"
	| "initialize"
	| "restart";
export type Options = {
	controllers: Controller[];
	validation?: {
		criterion: string;
		rows: { id: string; name: string; delay_s: number; badges: string[] }[];
	};
	scenarios: string[];
	speeds: number[];
};

export interface Controller {
	badges?: string[];
	id: string;
	name: string;
	description: string;
	live: boolean;
	unavailable?: string;
	supervised: boolean;
	config: Record<string, number>;
}
export interface Score {
	score: number;
	pressure: number;
	urgency: number;
	forecast: number;
	queue: number;
	state: string;
	discharges: number;
	discharge_vps: number;
	productive_s: number;
	lane_discharge?: number[];
	residual?: number[];
	saturated: boolean;
	saturated_s: number;
	remaining_s: number | null;
}
export interface Decision {
	elapsed_s?: number;
	id: number;
	time_s: number;
	approach?: string;
	phase: string;
	stage: string;
	requested: string | null;
	applied: string;
	accepted: boolean | null;
	explanation: string;
	override: string | null;
	fallback?: string;
	policy?: {
		model?: string;
		interval_s?: number;
		reason?: string;
		logits?: (number | null)[];
		legal?: boolean[];
		latency_us?: number;
		neural_count?: number;
		voluntary?: number;
		explanation: string;
		scores?: Record<Side, Score>;
		penalty: number | null;
		mode?: string;
		budget_s?: number;
		lane_recovery?: boolean;
		near: number;
		passage_s: number | null;
		gap_s: number;
		passage_gap_s: number;
		competing: string[];
		next_call: string | null;
	};
}
export interface Decisions {
	latest?: Decision;
	neural?: Decision;
	meaningful?: Decision;
	policy?: Decision;
	target: number;
	counts: Record<string, number>;
	fault: string | null;
	services?: Record<
		Side,
		{
			present: boolean;
			demand_red_s: number;
			since_service_s: number;
			remaining_s: number | null;
			overrides: number;
		}
	>;
}
