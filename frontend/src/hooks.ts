import type { Reroute } from "@sveltejs/kit/hooks";
import { CALL_SIGN_IN_PATH } from "#lib/wire.ts";
import { language } from "#lib/words.ts";

// The framed call sign-in page is prerendered per language at this route and served at the call sign-in address, so
// the browser's router finds the language's route for it; every other path stays where it is.
const FRAMED_SIGN_IN_ROUTE = "/login/framed";

export const reroute: Reroute = ({ url }) =>
    url.pathname === CALL_SIGN_IN_PATH ? `/${language}${FRAMED_SIGN_IN_ROUTE}` : undefined;
