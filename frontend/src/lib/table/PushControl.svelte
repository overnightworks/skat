<script lang="ts">
    import { words } from "#lib/words.ts";
    import { UP } from "./icons.ts";
    import type { PushIntents } from "./intents.ts";
    import PathIcon from "./PathIcon.svelte";
    import PutBack from "./PutBack.svelte";
    import type { PushScene } from "./pushing.ts";
    import StepKey from "./StepKey.svelte";
    import TwoTapKey from "./TwoTapKey.svelte";

    // The tray of the seat on turn before a Ramsch, which every look composes: take the skat, push it on or, where the
    // table allows it, declare a Grand Hand with a second tap; after the take, the two cards put back. It holds no live
    // region, since a refused step is said where the table says its notes. The class names are the look's hooks, shared
    // with the declarer's tray; the key the table waits on is the `StepKey`.
    const { part, pushing }: { part: PushScene; pushing: PushIntents } = $props();
</script>

<div class={["declare", "pushing", part.stage]}>
    {#if part.stage === "choosing"}
        <div class="declare-keys">
            <StepKey on={!part.busy} onclick={pushing.take}>
                <PathIcon path={UP} />{words["declare.takeTheSkat"]}
            </StepKey>
            <button type="button" class="button" disabled={part.busy} onclick={pushing.push}>
                {words["table.push"]}
            </button>
            {#if part.grandHand}
                <TwoTapKey
                    class="button"
                    idle={words["push.grandHand"]}
                    armedWord={words["push.grandHandAsk"]}
                    disabled={part.busy}
                    onconfirm={pushing.grandHand}
                />
            {/if}
        </div>
    {:else}
        <PutBack picked={part.picked} mayPutBack={part.mayPutBack} onputback={pushing.putBack} />
    {/if}
</div>
