<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import AnimationLayer from "#lib/table/AnimationLayer.svelte";
    import AskPlaque from "#lib/table/AskPlaque.svelte";
    import CallKey from "#lib/table/CallKey.svelte";
    import DeclareControl from "#lib/table/DeclareControl.svelte";
    import PushControl from "#lib/table/PushControl.svelte";
    import TableMenu from "#lib/table/TableMenu.svelte";
    import SitQuestion from "#lib/table/SitQuestion.svelte";
    import SoundButton from "#lib/table/SoundButton.svelte";
    import { marks } from "#lib/table/anchors.ts";
    import { seatSentence, type TableSurfaceScene } from "#lib/table/scene.ts";
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import { words } from "#lib/words.ts";
    import type { SurfaceLook } from "../look.ts";
    import Auction from "./Auction.svelte";
    import Backdrop from "./Backdrop.svelte";
    import Badge from "./Badge.svelte";
    import BidPanel from "./BidPanel.svelte";
    import Chair from "./Chair.svelte";
    import Felt from "./Felt.svelte";
    import Hand from "./Hand.svelte";
    import LastTrick from "./LastTrick.svelte";
    import Lamp from "./Lamp.svelte";
    import List from "./List.svelte";
    import ListKey from "./ListKey.svelte";
    import LobbyKey from "./LobbyKey.svelte";
    import NamedLine from "./NamedLine.svelte";
    import Plaque from "./Plaque.svelte";
    import SeriesEnd from "./SeriesEnd.svelte";
    import Skat from "./Skat.svelte";
    import Result from "./Result.svelte";
    import SeatRefusalText from "#lib/ui/SeatRefusalText.svelte";
    import Tray from "./Tray.svelte";
    import Trick from "./Trick.svelte";

    // Unter der Lampe: a pub table at night seen from a little above, under a hanging lamp. Only the felt is tilted;
    // everything a person reads stands upright. The room is measured in one unit that grows with the screen.
    const {
        look,
        scene,
        intents,
        kitWords,
    }: { look: SurfaceLook; scene: TableSurfaceScene; intents: SurfaceIntents; kitWords: KitWords } = $props();

    const notice = $derived(seatSentence(scene));
    // The game in play shows its plaque in the badge, in place of the mark; while the auction runs the badge tells it,
    // and while the declarer decides it tells who decides at which bid. While the page deals, the badge tells the deal
    // before any of them, since the auction already runs under it.
    const plaque = $derived(scene.auction.running ? null : scene.summary);
    const lampOrNone = $derived(plaque === null ? "lamp" : null);
</script>

<main
    class="lampe"
    data-look="lampe"
    data-theme="dark"
    data-motion={scene.motion}
    data-framed={scene.framed}
    aria-label={scene.name}
    class:lost={scene.status !== null}
>
    <Backdrop />
    <div class="stage">
        <Lamp />
        <Felt />
        <AnimationLayer reactions={scene.reactions} specs={look.reactions} />
        <header class="top">
            {#if !scene.framed}
                <LobbyKey lobby={scene.lobby} />
            {/if}
            <Badge mark={scene.deal === null ? lampOrNone : "deck"}>
                {#if scene.deal !== null}
                    {@const { gives, game } = scene.deal.badge}
                    <span class="says deal">
                        {#if gives !== null}
                            <b class="named"><NamedLine sentence={gives} /></b>
                        {/if}
                        {#if game !== null}
                            <span class="by">{game}</span>
                        {/if}
                    </span>
                {:else if plaque !== null}
                    <Plaque summary={plaque} />
                {:else if scene.auction.running}
                    <span class="says">
                        <b>{words["table.bidding"]}</b>
                        {#if scene.auction.standing !== null}
                            <span class="by">{scene.auction.standing.by}</span>
                        {/if}
                    </span>
                {:else if scene.declaringPlaque !== null}
                    {@const declaring = scene.declaringPlaque}
                    <span class="says">
                        {#if declaring.declared !== undefined}
                            <b class="named"><NamedLine sentence={declaring.declared} /></b>
                        {:else if declaring.line !== null}
                            <b>{declaring.line}</b>
                        {/if}
                        {#if declaring.bid !== null && declaring.line !== null}
                            <span class="by">{declaring.bid}</span>
                        {:else if declaring.bid !== null}
                            <b>{declaring.bid}</b>
                        {/if}
                    </span>
                {:else}
                    <b>{words[look.name]}</b>
                {/if}
            </Badge>
            <div class="tools">
                {#if scene.series !== null}
                    <ListKey series={scene.series} {intents} />
                {/if}
                <p class="watchers">
                    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                        <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" />
                        <circle cx="12" cy="12" r="3" />
                    </svg>
                    <b>{scene.watchers}</b>
                    <span class="reader">{words["table.watchers"]}</span>
                </p>
                <SoundButton place="bar" />
                <TableMenu
                    table={{
                        seated: scene.seated,
                        framed: scene.framed,
                        handRuns: scene.handRuns,
                        rules: scene.rules,
                        game: scene.game,
                        agents: scene.agents,
                        onstand: intents.stand,
                        oncopy: intents.copyLink,
                        onshorten: intents.earlyEnd.shorten,
                        onplayopen: intents.earlyEnd.playOpen,
                        ongiveup: intents.earlyEnd.giveUp,
                        onabort: intents.earlyEnd.abort,
                        onendseries: intents.seriesEnd.propose,
                    }}
                    {kitWords}
                />
            </div>
        </header>
        <div class="plaque-row">
            {#if scene.deal !== null}
                <p class="dealsteps" aria-hidden="true">
                    {#each scene.deal.steps as step, index (index)}
                        {#if index > 0}
                            <i>–</i>
                        {/if}
                        <span data-state={step.state}>{step.label}</span>
                    {/each}
                </p>
            {/if}
            {#if scene.request === null}
                <Auction auction={scene.auction} />
            {:else if scene.request.kind === "series-end"}
                <AskPlaque view={scene.request.ask} disabled={scene.request.busy} onanswer={intents.seriesEnd.answer} />
            {:else if scene.request.kind === "abort"}
                <AskPlaque
                    view={scene.request.ask}
                    disabled={scene.request.busy}
                    onanswer={intents.earlyEnd.answerAbort}
                />
            {:else}
                <AskPlaque
                    view={scene.request.ask}
                    disabled={scene.request.busy}
                    onanswer={intents.earlyEnd.answerGiveUp}
                />
            {/if}
            {#if scene.refusal !== null}
                <p class="notice"><SeatRefusalText line={scene.refusal} /></p>
            {:else if notice !== null}
                <p class="notice" aria-hidden="true">{notice}</p>
            {/if}
        </div>
        {#if scene.trick !== null}
            <Trick trick={scene.trick} />
        {/if}
        {#each scene.chairs as chair (chair.seat)}
            <Chair
                {chair}
                seeThrough={scene.seeThrough.has(chair.seat)}
                pile={scene.trick?.piles.get(chair.seat) ?? null}
                agentsCallable={scene.agents.shown}
                onsit={() => {
                    intents.sit(chair.seat);
                }}
                oninvite={intents.invite}
                oncallagent={intents.callAgent}
                ontap={() => {
                    intents.tap("coaster");
                }}
                onnudge={() => {
                    intents.nudge(chair.seat);
                }}
                {kitWords}
            />
        {/each}
        {#if scene.skat !== null}
            <Skat skat={scene.skat} />
        {/if}
        {#if scene.deal !== null}
            <i class="deck" data-side={scene.deal.side} aria-hidden="true" {@attach marks({ role: "deck" })}></i>
        {/if}
        {#if scene.result !== null}
            <Result result={scene.result} {intents} />
        {/if}
        {#if scene.seriesEnd !== null}
            <SeriesEnd end={scene.seriesEnd} {intents} />
        {/if}
        <LastTrick lastTrick={scene.lastTrick} {intents} />
        <Tray tray={scene.reactions.tray} specs={look.reactions} {intents} />
        <CallKey tableId={scene.agents.tableId} seated={scene.seated} />
        {#if scene.hand !== null}
            <Hand hand={scene.hand} follow={scene.follow} busy={scene.cardUnderWay} {intents} />
        {/if}
        <BidPanel part={scene.auction.bid} auction={intents.auction} />
        {#if scene.declaring !== null}
            <DeclareControl part={scene.declaring} declaring={intents.declaring} />
        {/if}
        {#if scene.pushing !== null}
            <PushControl part={scene.pushing} pushing={intents.pushing} />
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
        {#if scene.series !== null}
            <List name={scene.series.name} panel={scene.series.panel} {intents} />
        {/if}
    </div>
</main>
