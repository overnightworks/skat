<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import { onMount } from "svelte";
    import { lookUnderConstruction } from "#lib/looks/registry.ts";
    import { currentSettings, motionInForce } from "#lib/settings.svelte.ts";
    import {
        currentStage,
        jumpStageWhenHidden,
        lookingAt,
        motionOnStage,
        sweepingTo,
        takingCard,
        trickIsMoving,
    } from "#lib/stage.svelte.ts";
    import { tapCounts } from "#lib/tableReactions.svelte.ts";
    import CardSprite from "#lib/ui/CardSprite.svelte";
    import { agentsPanel } from "./agentsPanel.svelte.ts";
    import Announcement from "./Announcement.svelte";
    import { auctionWon } from "./auctionWon.svelte.ts";
    import { bidSentence } from "./bidChoice.svelte.ts";
    import { chairTalk } from "./chairTalk.svelte.ts";
    import { connection } from "./connection.svelte.ts";
    import { declareTalk, resetDeclareTalk, settleDeclaring } from "./declareTalk.svelte.ts";
    import { handMoments } from "./handMoments.svelte.ts";
    import { gameDealtAt, heldPlaces } from "./heldPlaces.svelte.ts";
    import { lobbyWaiting } from "./lobbyKey.svelte.ts";
    import { cancelNextSeries, nextSeries, reopenFromNewerSettings } from "./nextSeries.svelte.ts";
    import { pageIntents, surfaceIntents, tellOnTheNote } from "./intents.ts";
    import type { Face } from "./pageState.ts";
    import { pageScene, surfaceScene, told } from "./scene.ts";
    import { playedThisHand } from "./playedThisHand.svelte.ts";
    import { fallAhead, playTalk, resetPlayTalk, settleLift } from "./playTalk.svelte.ts";
    import { resultMoment } from "./resultMoment.svelte.ts";
    import { seatNote } from "./seatNote.svelte.ts";
    import {
        closeList,
        openedSheet,
        readClosedList,
        readOpenedSheet,
        rereadWhileOpen,
        seriesList,
        settleList,
    } from "./seriesList.svelte.ts";
    import StatusLine from "./StatusLine.svelte";
    import { stepSent } from "./stepSent.svelte.ts";
    import { trickMoments } from "./trickMoments.svelte.ts";

    // The page on a look that draws the whole surface, from its load on: the scene comes from the page's face, the look
    // draws it, and what the page says aloud is said here by its two live regions, never by a look. The moments that
    // move what a look draws are started here too, on the places the look marks: the trick's and the hands', and before
    // them the memory of where the held cards and the skat's stood, which measures a drawing before the look draws the next.
    // `streamedVersion` and `seatedAgents` are what the page's stream brought, which the agents list follows; the page
    // stays the stream's one owner.
    const {
        face,
        kitWords,
        streamedVersion,
        seatedAgents,
    }: { face: Face; kitWords: KitWords; streamedVersion: number | null; seatedAgents: string } = $props();

    const look = lookUnderConstruction;
    const scene = $derived(
        face.kind === "table"
            ? surfaceScene(
                  face.table,
                  tapCounts(),
                  {
                      notice: seatNote()?.text ?? null,
                      planTakenBack: bidSentence(),
                      ...chairTalk,
                      waiting: lobbyWaiting.count,
                  },
                  {
                      played: playTalk,
                      result: { ...resultMoment, sentFrom: stepSent.fromVersion },
                      trick: {
                          stage: currentStage(),
                          mode: currentSettings().lastTrick,
                          motion: motionInForce(),
                          looking: lookingAt() !== null,
                      },
                      status: connection.sentence,
                      auctionWon: auctionWon.now,
                      declaring: declareTalk,
                      series: { list: seriesList, sheet: openedSheet },
                      nextSeries: nextSeries.changing,
                      agents: { streamedVersion, seatedAgents, shown: agentsPanel.shown },
                  },
              )
            : pageScene(face.state, connection.sentence, lobbyWaiting.count, { list: seriesList, sheet: openedSheet }),
    );

    const tableScene = $derived(scene.page === null ? scene : null);

    onMount(jumpStageWhenHidden);

    const game = $derived(face.kind === "table" ? gameDealtAt(face.table) : null);
    const ownCards = $derived((tableScene?.hand?.cards ?? []).map(({ card }) => card));
    const others = $derived((tableScene?.chairs ?? []).filter((chair) => !chair.mine));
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
            new Map(
                (tableScene?.chairs ?? []).flatMap((chair) =>
                    chair.faceDown === null ? [] : [[chair.seat, chair.faceDown]],
                ),
            ),
        placesBefore,
        motion: motionOnStage,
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

    $effect(() => closeList);
    $effect(() => cancelNextSeries);
    $effect(() => resetPlayTalk);
    $effect(() => resetDeclareTalk);
</script>

<CardSprite />
{#if scene.page === null && face.kind === "table"}
    <look.renderer {look} {scene} intents={surfaceIntents(face.table)} {kitWords} />
{:else if scene.page !== null}
    <look.pages {look} {scene} intents={pageIntents} {kitWords} />
{/if}
<StatusLine text={scene.status} />
<Announcement text={told(scene)} />
