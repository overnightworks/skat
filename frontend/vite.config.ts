import adapter from "@sveltejs/adapter-static";
import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
    build: {
        // The maps feed the browser coverage report; the bundle carries no pointer to them and the image ships none.
        sourcemap: "hidden",
    },
    // Svelte's mount needs its browser build under Vitest; the page build resolves as before.
    resolve: mode === "test" ? { conditions: ["browser"] } : undefined,
    test: {
        sequence: { shuffle: true },
        environment: "node",
        include: ["src/**/*.test.ts"],
        coverage: {
            provider: "v8",
            include: [
                "src/lib/**/*.ts",
                "src/routes/(start)/tables.ts",
                "src/routes/(start)/seriesList.ts",
                "src/routes/(start)/seriesCommands.ts",
                "src/routes/(start)/reaction.ts",
                "src/routes/(start)/flight.ts",
                "src/routes/(start)/openTable.ts",
                "src/routes/(start)/lobby.ts",
                "src/routes/(start)/agents.ts",
                "src/routes/(start)/nudge.ts",
                "src/routes/(start)/openingRules.ts",
                // The browser coverage of the end-to-end run holds the pages' bundles, never the worker.
                "static/service-worker.js",
                // It drops a page's counts at a form post, and so never sees this log-out form's submit handler.
                "src/lib/ui/SkatAccountMenu.svelte",
            ],
            // wire.ts is generated.
            // The words loader and the per-language word modules are generated.
            exclude: ["src/lib/**/wire.ts", "src/lib/**/words/*.ts", "**/*.test.ts"],
            reporter: [
                ["text", { skipFull: false }],
                ["lcov", { projectRoot: ".." }],
            ],
            thresholds: { branches: 100, lines: 100, functions: 100, statements: 100 },
        },
    },
    plugins: [
        sveltekit({
            adapter: adapter({
                pages: "../src/skat/web/build",
                assets: "../src/skat/web/build",
                fallback: "index.html",
            }),
            // Absolute asset paths: the sign-in pages are served at /login and /auth/callback, where kit's relative default would resolve wrongly.
            paths: { relative: false },
            // The crawler would follow the card's /auth/start link and fail the build on a route that is not a page.
            prerender: { crawl: false },
            dynamicCompileOptions: ({ filename }) => (filename.includes("node_modules") ? undefined : { runes: true }),
        }),
    ],
}));
