// The shapes of docs/contracts.md sections 7 and 8.

export interface PendingConfirm {
  id: string;
  expires_at: string;
}

export interface PageLink {
  url: string;
  label: string;
}

export type CommandStatus = "ok" | "error" | "confirm" | "suggestion" | "unknown" | "cancelled" | "rejected";

export interface CommandResult {
  status: CommandStatus;
  reply: string;
  personality: string;
  action: string | null;
  heard: string | null;
  suggestion: string | null;
  confirm: PendingConfirm | null;
  /** A web page to open on this device. */
  link?: PageLink;
}

export interface AuthStatus {
  unlocked: boolean;
  methods: string[];
  test_services: boolean;
  clip_seconds: number;
}

export type Answer = "yes" | "no";
export type ClipSource = "phone" | "laptop";

export type ClientMessage =
  | { type: "text"; id: string; text: string; confirm_id?: string }
  | { type: "clip.start"; id: string; mime: string; source: ClipSource; confirm_id?: string }
  | { type: "clip.end"; id: string }
  | { type: "clip.cancel"; id: string }
  | { type: "confirm"; id: string; confirm_id: string; answer: Answer }
  | { type: "ping" };

export interface AudioHeader {
  type: "audio";
  id: string;
  seq: number;
  filler: boolean;
  mime: string;
}

export type ServerMessage =
  | ({ type: "result"; id: string } & CommandResult)
  | AudioHeader
  | { type: "audio.end"; id: string; ok: boolean }
  | { type: "error"; id: string; code: string; message: string }
  | { type: "locked" }
  | { type: "pong" };
