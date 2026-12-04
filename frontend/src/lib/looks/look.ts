import type { KitWords } from "overnightworks-design";
import type { Component } from "svelte";
import type { AnimationSpec, ChairMomentSpecs } from "#lib/table/animation.ts";
import type { Emote, PageScene, Reaction, TableScene, TableSurfaceScene } from "#lib/table/scene.ts";
import type { PageIntents, SurfaceIntents, TableIntents } from "#lib/table/intents.ts";
import type { Key } from "#lib/words.ts";

/** A piece of furniture a look draws on the felt: the object of the table it is, and the component that draws it. */
export interface Furnishing {
    readonly object: Reaction;
    readonly Piece: Component<{ taps: number; label: string; ontap: () => void }>;
}

/** The component set that draws a look's table from the scene, handing each gesture to the intents. */
export type Renderer = Component<{ look: LookEntry; scene: TableScene; intents: TableIntents }>;

/** One table style's look, which the registry finds by the style: its name, the renderer that draws it and the furniture that stands on its felt. */
export interface LookEntry {
    readonly name: Key;
    readonly renderer: Renderer;
    readonly furniture: readonly Furnishing[];
}

/** The component that draws the whole table surface from the scene: the room, the chairs and every control on them, handing each gesture to the intents. */
export type SurfaceRenderer = Component<{
    look: SurfaceLook;
    scene: TableSurfaceScene;
    intents: SurfaceIntents;
    /** The kit's words, which its account menu in the table's menu speaks. */
    kitWords: KitWords;
}>;

/** The component that draws the page while it shows no running table: the room and what the page says, with no table in it. */
export type PageRenderer = Component<{
    look: SurfaceLook;
    scene: PageScene;
    intents: PageIntents;
    /** The kit's words, which its account menu in the table's menu speaks. */
    kitWords: KitWords;
}>;

/**
 * A look that draws the whole surface: its name, its renderer of a running table, its renderer of the page without one,
 * and, as data, its built-in animation of each emote and the moments that play on what it marks at its chairs.
 */
export interface SurfaceLook {
    readonly name: Key;
    readonly renderer: SurfaceRenderer;
    readonly pages: PageRenderer;
    readonly reactions: Readonly<Record<Emote, AnimationSpec>>;
    readonly chairMoments: Readonly<ChairMomentSpecs>;
}
