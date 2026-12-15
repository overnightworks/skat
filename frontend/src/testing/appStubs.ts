import { vi } from "vitest";

// The kit's router is not mounted in the browser tests: the page reads its address and leaves through these two.
vi.mock("$app/state", () => import("./appState.ts"));
vi.mock("$app/navigation", () => ({ goto: vi.fn() }));
