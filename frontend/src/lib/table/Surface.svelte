<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import { onMount, untrack } from "svelte";
    import { grumblingAt } from "#lib/bell.svelte.ts";
    import type { SurfaceLook } from "#lib/looks/look.ts";
    import { seatRefusalLine } from "#lib/seatRefusal.ts";
    import { currentSettings, motionInForce } from "#lib/settings.svelte.ts";
    import {
        currentStage,
        dealHoldsTheKeys,
        dealLeavesTheDeck,
        dealStep,
        endDealing,
        jumpStageWhenHidden,
        lookingAt,
        motionOnStage,
        sweepingTo,
        takingCard,
        trickIsMoving,
    } from "#lib/stage.svelte.ts";
    import { flyingEmotes, tapCounts } from "#lib/tableReactions.svelte.ts";
    import { buzzForWord } from "#lib/tableSound.ts";
    import CardSprite from "#lib/ui/CardSprite.svelte";
    import { agentsPanel } from "./agentsPanel.svelte.ts";
    import Announcement from "./Announcement.svelte";
    import { auctionWon } from "./auctionWon.svelte.ts";
    import { bidSentence } from "./bidChoice.svelte.ts";
    import { call } from "./call.svelte.ts";
    import { chairMoments } from "./chairMoments.svelte.ts";
    import { chairTalk } from "./chairTalk.svelte.ts";
    import { connection } from "./connection.svelte.ts";
    import { dealMoments } from "./dealMoments.svelte.ts";
    import { declareTalk, resetDeclareTalk, settleDeclaring } from "./declareTalk.svelte.ts";
    import { handMoments } from "./handMoments.svelte.ts";
    import { gameDealtAt, heldPlaces } from "./heldPlaces.svelte.ts";
    import { lobbyWaiting } from "./lobbyKey.svelte.ts";
    import { cancelNextSeries, nextSeries, reopenFromNewerSettings } from "./nextSeries.svelte.ts";
    import { nudgeOffer } from "./nudgeOffer.svelte.ts";
    import { endDeal, pageIntents, surfaceIntents, tellOnTheNote } from "./intents.ts";
    import type { Face } from "./pageState.ts";
    import { pageScene, surfaceScene, told } from "./scene.ts";
    import { playedThisHand } from "./playedThisHand.svelte.ts";
    import { reactionMoments } from "./reactionMoments.svelte.ts";
    import { fallAhead, playTalk, resetPlayTalk, settleLift } from "./playTalk.svelte.ts";
    import { resultMoment } from "./resultMoment.svelte.ts";
    import { seatNote } from "./seatNote.svelte.ts";
    import {
        closeList,
        openedSheet,
        readClosedList,
        readOpenedSheet,
        readResultCourse,
        rereadWhileOpen,
        resultCourse,
        seriesList,
        settleList,
    } from "./seriesList.svelte.ts";
    import StatusLine from "./StatusLine.svelte";
    import { stepSent } from "./stepSent.svelte.ts";
    import { trickMoments } from "./trickMoments.svelte.ts";

    // The page on a look that draws the whole surface, from its load on: the scene comes from the page's face, the look
    // draws it, and what the page says aloud is said here by its two live regions, never by a look. The moments that
    // move what a look draws are started here too, on the places the look marks: the trick's, the hands', the deal's, the
    // reactions' and the chairs', and before them the memory of where the held cards and the skat's stood, which
    // measures a drawing before the look draws the next. The bell's minute runs here as well, one for each chair. While
    // the deal holds the bid keys, any tap on the page and any key press ends it: the page listens for them here, since
    // a tap lands on whatever lies under it and a key press belongs to no element of a look. `streamedVersion` and
    // `seatedAgents` are what the page's stream brought, which the agents list follows; the page stays the stream's one
    // owner.
    const {
        look,
        face,
        kitWords,
        streamedVersion,
        seatedAgents,
    }: {
        look: SurfaceLook;
        face: Face;
        kitWords: KitWords;
        streamedVersion: number | null;
        seatedAgents: string;
    } = $props();

    const shown = $derived(face.kind === "table" ? face.table : null);
    const thrown = reactionMoments({
        flying: flyingEmotes,
        specs: untrack(() => look.reactions),
        table: () => shown,
        motion: motionOnStage,
    });
    const nudging = { offeredAt: nudgeOffer(() => shown), grumblingAt };
    const dealing = $derived(dealHoldsTheKeys());
    const scene = $derived(
        face.kind === "table"
            ? surfaceScene(
                  face.table,
                  kitWords,
                  tapCounts(),
                  {
                      notice: seatNote()?.text ?? null,
                      planTakenBack: bidSentence(),
                      ...chairTalk,
                      refusal: seatRefusalLine(chairTalk.refusal, kitWords),
                      waiting: lobbyWaiting.count,
                  },
                  {
                      played: playTalk,
                      result: { ...resultMoment, sentFrom: stepSent.fromVersion, course: resultCourse },
                      trick: {
                          stage: currentStage(),
                          mode: currentSettings().lastTrick,
                          motion: motionInForce(),
                          looking: lookingAt() !== null,
                      },
                      status: connection.sentence,
                      auctionWon: auctionWon.now,
                      dealing: dealing ? { step: dealStep() } : null,
                      declaring: declareTalk,
                      series: { list: seriesList, sheet: openedSheet },
                      nextSeries: nextSeries.changing,
                      reactions: thrown,
                      agents: { streamedVersion, seatedAgents, shown: agentsPanel.shown },
                      nudging,
                      call,
                  },
              )
            : pageScene(
                  face.state,
                  connection.sentence,
                  lobbyWaiting.count,
                  { list: seriesList, sheet: openedSheet },
                  call.framed,
              ),
    );

    const tableScene = $derived(scene.page === null ? scene : null);

    onMount(jumpStageWhenHidden);

    const game = $derived(face.kind === "table" ? gameDealtAt(face.table) : null);
    const ownCards = $derived((tableScene?.hand?.cards ?? []).map(({ card }) => card));
    const chairs = $derived(tableScene?.chairs ?? []);
    const others = $derived(chairs.filter((chair) => !chair.mine));
    const openCards = $derived(others.flatMap((chair) => chair.open ?? []));
    const skatCount = $derived(tableScene?.skat?.count ?? 0);

    const held = $derived({ game, own: ownCards, open: openCards, skat: skatCount });

    const placesBefore = heldPlaces(() => held);

    trickMoments({
        trick: () => tableScene?.trick ?? null,
        playedThisHand,
        heldPlaceBefore: placesBefore.held,
        takingSeat: () => takingCard()?.seat ?? null,
        sweepingTo,
        motion: motionOnStage,
    });

    handMoments({
        held: () => held,
        hidden: () =>
            new Map(chairs.flatMap((chair) => (chair.faceDown === null ? [] : [[chair.seat, chair.faceDown]]))),
        placesBefore,
        motion: motionOnStage,
    });

    dealMoments({
        dealing: () => dealing,
        motion: motionOnStage,
        game: () => game,
        chairs: () => chairs,
        own: () => ownCards,
        skat: () => skatCount,
        end: endDealing,
        leaves: dealLeavesTheDeck,
    });

    chairMoments({
        specs: untrack(() => look.chairMoments),
        table: () => shown,
        chairs: () => chairs,
        coasterTaps: () => tapCounts().coaster ?? 0,
        motion: motionOnStage,
        buzz: buzzForWord,
    });

    $effect(() => {
        if (face.kind === "table") settleLift(face.table);
    });

    $effect(() => {
        if (face.kind === "table") fallAhead(face.table.id, face.table, trickIsMoving(), tellOnTheNote);
    });

    $effect(() => {
        if (face.kind === "table") settleDeclaring(face.table);
    });

    $effect(() => {
        if (face.kind === "table") settleList(face.table);
    });

    $effect(() => {
        if (face.kind === "table") return rereadWhileOpen(face.table);
    });

    $effect(() => {
        if (face.kind === "table") reopenFromNewerSettings(face.table);
    });

    // The sheet of the game opened from the list is read for the table the page shows, running or ended.
    const closedId = $derived(face.kind === "page" && face.state.kind === "closed" ? face.state.tableId : null);
    $effect(() => (closedId === null ? undefined : readClosedList(closedId)));

    const tableId = $derived(face.kind === "table" ? face.table.id : closedId);
    $effect(() => (tableId === null ? undefined : readOpenedSheet(tableId)));

    readResultCourse(() => shown);

    $effect(() => closeList);
    $effect(() => cancelNextSeries);
    $effect(() => resetPlayTalk);
    $effect(() => resetDeclareTalk);
</script>

<svelte:window onpointerdowncapture={dealing ? endDeal : undefined} onkeydowncapture={dealing ? endDeal : undefined} />

<CardSprite />
{#if scene.page === null && face.kind === "table"}
    <look.renderer {look} {scene} intents={surfaceIntents(face.table)} {kitWords} />
{:else if scene.page !== null}
    <look.pages {look} {scene} intents={pageIntents} {kitWords} />
{/if}
<StatusLine text={scene.status} />
<Announcement text={told(scene)} />
