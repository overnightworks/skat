<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import NewTable from "#lib/table/NewTable.svelte";
    import TableMenu from "#lib/table/TableMenu.svelte";
    import type { PageIntents } from "#lib/table/intents.ts";
    import type { PageScene } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";
    import type { SurfaceLook } from "../look.ts";
    import Backdrop from "./Backdrop.svelte";
    import Badge from "./Badge.svelte";
    import Block from "./Block.svelte";
    import EndCard from "./EndCard.svelte";
    import Felt from "./Felt.svelte";
    import Lamp from "./Lamp.svelte";
    import List from "./List.svelte";
    import LobbyKey from "./LobbyKey.svelte";

    // The room while the page shows no running table: the lamp over an empty felt, with the lobby key in reach outside a call and,
    // once the page knows there is no table to play at, the menu. A menu that opened while the table loads would close
    // as the table arrives, so the loading room has none. A table that is missing or ended says so on a plate over
    // the felt and offers another; a load that failed says so and what to do. What the page says aloud is said by
    // lib/table/, so the plate only draws it. An ended table that finished games shows its standings and its games as the
    // Skatblock on the plate, and a game opens its sheet in a dialog.
    const {
        look,
        scene,
        intents,
        kitWords,
    }: { look: SurfaceLook; scene: PageScene; intents: PageIntents; kitWords: KitWords } = $props();

    const page = $derived(scene.page);
</script>

<main
    class="lampe page"
    data-look="lampe"
    data-theme="dark"
    data-framed={scene.framed}
    aria-label={scene.name}
    class:lost={scene.status !== null}
>
    <Backdrop />
    <div class="stage">
        <Lamp />
        <Felt />
        <header class="top">
            {#if !scene.framed}
                <LobbyKey lobby={scene.lobby} />
            {/if}
            <Badge><b>{words[look.name]}</b></Badge>
            {#if page.kind !== "loading"}
                <div class="tools">
                    <TableMenu table={null} {kitWords} />
                </div>
            {/if}
        </header>
        {#if page.kind === "closed" && scene.games !== null}
            {@const games = scene.games}
            <section class="page-plate closed-plate" data-page="closed" aria-label={page.heading}>
                <EndCard card={page} heading="h1" />
                <Block panel={games.block} onopengame={intents.series.openGame} />
                <NewTable />
            </section>
            <List name={games.name} panel={games.opened} {intents} />
        {:else if page.kind !== "loading"}
            <section class="page-plate" data-page={page.kind}>
                <span class="page-glyph" aria-hidden="true">
                    <svg viewBox="0 0 24 24" focusable="false">
                        {#if page.kind === "missing"}
                            <path d="M9.2 9.2a2.9 2.9 0 1 1 4 2.7c-.7.3-1.2.9-1.2 1.6v.8" />
                            <circle class="dot" cx="12" cy="18" r="1" />
                        {:else if page.kind === "ended"}
                            <circle cx="12" cy="12" r="8.5" />
                            <path d="M12 7.5V12l3 2" />
                        {:else}
                            <path d="M12 4 21 19.5H3z" />
                            <path d="M12 10v4.5" />
                            <circle class="dot" cx="12" cy="17" r="0.6" />
                        {/if}
                    </svg>
                </span>
                <h1>{page.heading}</h1>
                {#if page.kind === "failed"}
                    <p>{page.hint}</p>
                {:else}
                    <NewTable />
                {/if}
            </section>
        {/if}
    </div>
</main>
