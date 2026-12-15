import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { TestProject } from "vitest/node";
import type { Transcript } from "./wirePlayer.ts";

declare module "vitest" {
    export interface ProvidedContext {
        transcripts: Transcript[];
    }
}

const DIRECTORY_VARIABLE = "SKAT_WIRE_TRANSCRIPTS_DIR";
const REPOSITORY = join(import.meta.dirname, "..", "..", "..");

/** The backend's own transcripts, made by the pytest module that owns them in a directory that goes with the run. */
export default function setup({ provide }: TestProject): () => void {
    const directory = mkdtempSync(join(tmpdir(), "skat-transcripts-"));
    execFileSync("uv", ["run", "pytest", "tests/web/test_give_up_transcripts.py", "-q", "-p", "no:randomly"], {
        cwd: REPOSITORY,
        env: { ...process.env, [DIRECTORY_VARIABLE]: directory },
        stdio: ["ignore", "inherit", "inherit"],
    });
    const files = readdirSync(directory);
    if (files.length === 0) throw new Error("the backend wrote no transcript");
    provide(
        "transcripts",
        files.map((file) => JSON.parse(readFileSync(join(directory, file), "utf-8")) as Transcript),
    );
    return () => {
        rmSync(directory, { recursive: true });
    };
}
