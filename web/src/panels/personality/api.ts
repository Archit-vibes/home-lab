import { request } from "../../api/client";

export interface Personality {
  id: string;
  name: string;
  /** A word the page maps to colours (docs/contracts.md section 10). */
  theme: string;
  voice_engine: string;
}

export interface Personalities {
  active: string;
  items: Personality[];
}

export interface PersonalityApi {
  list: () => Promise<Personalities>;
  setActive: (id: string) => Promise<{ active: string }>;
}

export const personalityApi: PersonalityApi = {
  list: () => request("/api/personalities"),
  setActive: (id) => request("/api/personalities/active", { method: "PUT", json: { id } }),
};

export const avatarUrl = (id: string): string => `/api/personalities/${encodeURIComponent(id)}/avatar`;
