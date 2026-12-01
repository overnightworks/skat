import type { SurfaceLook } from "../look.ts";
import "./room.css";
import "./chairs.css";
import "./controls.css";
import "./frame.css";
import "./faces.css";
import "./auction.css";
import "./hand.css";
import "./skat.css";
import "./result.css";
import "./trick.css";
import Table from "./Table.svelte";

const lampe: SurfaceLook = { name: "look.lampeName", renderer: Table };

export default lampe;
