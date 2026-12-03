import { LOOK_MANIFESTS } from "#lib/looks/registry.ts";
import type { RequestHandler } from "./$types";

// The build writes what each look announces for the server, which reads `looks.json` at its start; the page's own keys
// of a manifest stay out of the server's format.
export const prerender = true;

export const GET: RequestHandler = () =>
    Response.json(LOOK_MANIFESTS.map(({ style, objects }) => ({ style, objects })));
