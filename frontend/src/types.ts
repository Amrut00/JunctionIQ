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
	remaining_s: number;
}
export interface Analytics {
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
export type Options = { scenarios: string[]; speeds: number[] };
