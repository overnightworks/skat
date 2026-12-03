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
    import { seedOf } from "#lib/takt/seed.ts";
    import CardSprite from "#lib/ui/CardSprite.svelte";
    import Announcement from "./Announcement.svelte";
    import { auctionWon } from "./auctionWon.svelte.ts";
    import { bidSentence } from "./bidChoice.svelte.ts";
    import { chairTalk } from "./chairTalk.svelte.ts";
    import { connection } from "./connection.svelte.ts";
    import { declareTalk, resetDeclareTalk, settleDeclaring } from "./declareTalk.svelte.ts";
    import { handMoments } from "./handMoments.svelte.ts";
    import { heldPlaces } from "./heldPlaces.svelte.ts";
    import { lobbyWaiting } from "./lobbyKey.svelte.ts";
    import { surfaceIntents, tellOnTheNote } from "./intents.ts";
    import type { Face } from "./pageState.ts";
    import { pageScene, surfaceScene, told } from "./scene.ts";
    import { playedThisHand } from "./playedThisHand.svelte.ts";
    import { fallAhead, playTalk, resetPlayTalk, settleLift } from "./playTalk.svelte.ts";
    import { resultMoment } from "./resultMoment.svelte.ts";
    import { seatNote } from "./seatNote.svelte.ts";
    import StatusLine from "./StatusLine.svelte";
    import { stepSent } from "./stepSent.svelte.ts";
    import { trickMoments } from "./trickMoments.svelte.ts";

    // The page on a look that draws the whole surface, from its load on: the scene comes from the page's face, the look
    // draws it, and what the page says aloud is said here by its two live regions, never by a look. The moments that
    // move what a look draws are started here too, on the places the look marks: the trick's and the hands', and before
    // them the memory of where the held cards and the skat's stood, which measures a drawing before the look draws the next.
    const { face, kitWords }: { face: Face; kitWords: KitWords } = $props();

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
                  },
              )
            : pageScene(face.state, connection.sentence, lobbyWaiting.count),
    );

    const tableScene = $derived(scene.page === null ? scene : null);

    onMount(jumpStageWhenHidden);

    // The game a hand's cards are held in, which holds from the deal through the declaring to the last trick.
    const game = $derived(face.kind === "table" && face.table.hand !== null ? seedOf(face.table) : null);
    const ownCards = $derived((tableScene?.hand?.cards ?? []).map(({ card }) => card));
    const others = $derived((tableScene?.chairs ?? []).filter((chair) => !chair.mine));
    const openCards = $derived(others.flatMap((chair) => chair.open ?? []));
    const skatCount = $derived(tableScene?.skat?.count ?? 0);

    const placesBefore = heldPlaces(() => ({ game, cards: [...ownCards, ...openCards], skat: skatCount }));

    trickMoments({
        trick: () => tableScene?.trick ?? null,
        playedThisHand,
        heldPlaceBefore: placesBefore.held,
        takingSeat: () => takingCard()?.seat ?? null,
        sweepingTo,
        motion: motionOnStage,
    });

    handMoments({
        game: () => game,
        own: () => ownCards,
        open: () => openCards,
        skat: () => skatCount,
        hidden: () =>
            new Map(
                others.flatMap((chair) =>
                    chair.open === null && chair.hand !== null ? [[chair.seat, chair.hand.cardsLeft]] : [],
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

    $effect(() => resetPlayTalk);
    $effect(() => resetDeclareTalk);
</script>

<CardSprite />
{#if scene.page === null && face.kind === "table"}
    <look.renderer {look} {scene} intents={surfaceIntents(face.table)} {kitWords} />
{:else if scene.page !== null}
    <look.pages {look} {scene} {kitWords} />
{/if}
<StatusLine text={scene.status} />
<Announcement text={told(scene)} />
