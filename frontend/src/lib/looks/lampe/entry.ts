import type { SurfaceLook } from "../look.ts";
import "./room.css";
import "./chairs.css";
import "./controls.css";
import "./frame.css";
import "./faces.css";
import "./auction.css";
import "./declare.css";
import "./hand.css";
import "./skat.css";
import "./result.css";
import "./trick.css";
import "./pages.css";
import "./list.css";
import "./end.css";
import "./sound.css";
import "./reactions.css";
import "./call.css";
import Page from "./Page.svelte";
import { chairMoments, reactions } from "./reactions.ts";
import Table from "./Table.svelte";

const lampe: SurfaceLook = { name: "look.lampeName", renderer: Table, pages: Page, reactions, chairMoments };

export default lampe;
