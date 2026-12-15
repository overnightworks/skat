import { playwright } from "@vitest/browser-playwright";
import { defineConfig } from "vitest/config";
import app from "./vite.config.ts";

// The page's browser tests: the real table page in Chromium, replaying what the backend said. Its own file, so
// `vitest run` and the coverage thresholds of vite.config.ts stay as they are.
export default defineConfig((env) => ({
    ...app(env),
    test: {
        sequence: { shuffle: true },
        include: ["src/**/*.replay.spec.ts"],
        setupFiles: ["src/testing/appStubs.ts"],
        globalSetup: ["src/testing/wireTranscripts.ts"],
        browser: {
            enabled: true,
            // The test page is a frame inside the runner's own page; a window wider than the widest case keeps every width on screen.
            provider: playwright({ contextOptions: { viewport: { width: 1920, height: 1200 } } }),
            headless: true,
            screenshotFailures: false,
            instances: [{ browser: "chromium" }],
        },
    },
}));
