<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import { onMount } from "svelte";
    import { lookUnderConstruction } from "#lib/looks/registry.ts";
    import { currentSettings, motionInForce } from "#lib/settings.svelte.ts";
    import { currentStage, jumpStageWhenHidden } from "#lib/stage.svelte.ts";
    import { tapCounts } from "#lib/tableReactions.svelte.ts";
    import CardSprite from "#lib/ui/CardSprite.svelte";
    import type { Table } from "../../routes/(start)/tables.ts";
    import Announcement from "./Announcement.svelte";
    import { bidSentence } from "./bidChoice.svelte.ts";
    import { chairTalk } from "./chairTalk.svelte.ts";
    import { lobbyWaiting } from "./lobbyKey.svelte.ts";
    import { surfaceIntents } from "./intents.ts";
    import { surfaceScene, told } from "./scene.ts";
    import { playTalk, resetPlayTalk, settleLift } from "./playTalk.svelte.ts";
    import { resultMoment } from "./resultMoment.svelte.ts";
    import { seatNote } from "./seatNote.svelte.ts";
    import { stepSent } from "./stepSent.svelte.ts";

    // A running table on a look that draws the whole surface: the scene comes from the page's table, the look draws
    // it, and what the table says aloud is said here, never by a look.
    const { table, kitWords }: { table: Table; kitWords: KitWords } = $props();

    const look = lookUnderConstruction;
    const intents = $derived(surfaceIntents(table));
    const scene = $derived(
        surfaceScene(
            table,
            tapCounts(),
            {
                notice: seatNote()?.text ?? null,
                planTakenBack: bidSentence(),
                ...chairTalk,
                waiting: lobbyWaiting.count,
            },
            playTalk,
            { ...resultMoment, sentFrom: stepSent.fromVersion },
            { stage: currentStage(), mode: currentSettings().lastTrick, motion: motionInForce() },
        ),
    );

    onMount(jumpStageWhenHidden);

    $effect(() => {
        settleLift(table);
    });

    $effect(() => resetPlayTalk);
</script>

<CardSprite />
<look.renderer {look} {scene} {intents} {kitWords} />
<Announcement text={told(scene)} />
