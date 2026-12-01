<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import BidControl from "#lib/table/BidControl.svelte";
    import TableMenu from "#lib/table/TableMenu.svelte";
    import SitQuestion from "#lib/table/SitQuestion.svelte";
    import { seatSentence, type SurfaceScene } from "#lib/table/scene.ts";
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import { words } from "#lib/words.ts";
    import type { SurfaceLook } from "../look.ts";
    import Auction from "./Auction.svelte";
    import Chair from "./Chair.svelte";
    import Hand from "./Hand.svelte";
    import Lamp from "./Lamp.svelte";
    import Plaque from "./Plaque.svelte";
    import Skat from "./Skat.svelte";
    import Result from "./Result.svelte";
    import Trick from "./Trick.svelte";

    // Unter der Lampe: a pub table at night seen from a little above, under a hanging lamp. Only the felt is tilted;
    // everything a person reads stands upright. The room is measured in one unit that grows with the screen.
    const {
        look,
        scene,
        intents,
        kitWords,
    }: { look: SurfaceLook; scene: SurfaceScene; intents: SurfaceIntents; kitWords: KitWords } = $props();

    const notice = $derived(seatSentence(scene));
</script>

<main class="lampe" data-look="lampe" data-motion={scene.motion} aria-label={scene.name}>
    <div class="room" aria-hidden="true">
        <div class="wall"></div>
        <div class="cone"></div>
    </div>
    <div class="stage">
        <Lamp />
        <div class="plane-wrap" aria-hidden="true">
            <div class="plane">
                <div class="wood"></div>
                <div class="felt"></div>
            </div>
        </div>
        <header class="top">
            <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the scene resolves the destination in lib/table/lobbyKey -->
            <a class="lobby-key" href={scene.lobby.href} aria-label={scene.lobby.name}>
                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                    <path d="M14.5 5.5 8 12l6.5 6.5" />
                </svg>
                <span aria-hidden="true">{words["table.lobby"]}</span>
                {#if scene.lobby.mark !== null}
                    <b aria-hidden="true">{scene.lobby.mark}</b>
                {/if}
            </a>
            <div class="badge">
                {#if scene.summary !== null && !scene.auction.running}
                    <Plaque summary={scene.summary} />
                {:else}
                    <svg viewBox="0 0 64 64" focusable="false" aria-hidden="true">
                        <path d="M32 2v14" fill="none" stroke="currentColor" stroke-width="2" />
                        <path d="M14 34c0-10 8-18 18-18s18 8 18 18z" fill="currentColor" />
                        <ellipse class="badge-bulb" cx="32" cy="36" rx="6" ry="3" />
                        <path class="badge-light" d="M20 38L6 62h52L44 38z" />
                    </svg>
                    {#if scene.auction.running}
                        <span class="says">
                            <b>{words["table.bidding"]}</b>
                            {#if scene.auction.standing !== null}
                                <span class="by">{scene.auction.standing.by}</span>
                            {/if}
                        </span>
                    {:else}
                        <b>{words[look.name]}</b>
                    {/if}
                {/if}
            </div>
            <div class="tools">
                <p class="watchers">
                    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                        <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" />
                        <circle cx="12" cy="12" r="3" />
                    </svg>
                    <b>{scene.watchers}</b>
                    <span class="reader">{words["table.watchers"]}</span>
                </p>
                <TableMenu
                    seated={scene.seated}
                    handRuns={scene.handRuns}
                    rules={scene.rules}
                    {kitWords}
                    onstand={intents.stand}
                    oncopy={intents.copyLink}
                />
            </div>
        </header>
        <Auction auction={scene.auction} />
        {#if scene.trick !== null}
            <Trick trick={scene.trick} />
        {/if}
        {#each scene.chairs as chair (chair.seat)}
            <Chair
                {chair}
                pile={scene.trick?.piles.get(chair.seat) ?? null}
                onsit={() => {
                    intents.sit(chair.seat);
                }}
            />
        {/each}
        {#if scene.skat !== null}
            <Skat skat={scene.skat} />
        {/if}
        {#if scene.result !== null}
            <Result result={scene.result} {intents} />
        {/if}
        {#if scene.hand !== null}
            <Hand hand={scene.hand} follow={scene.follow} busy={scene.cardUnderWay} {intents} />
        {/if}
        <BidControl part={scene.auction.bid} auction={intents.auction} />
        {#if notice !== null}
            <p class="notice" aria-hidden="true">{notice}</p>
        {/if}
        {#if scene.question !== null}
            {@const asked = scene.question}
            <SitQuestion
                question={asked}
                onsit={() => {
                    intents.answer(asked.seat);
                }}
                ondecline={intents.decline}
            />
        {/if}
    </div>
</main>
