<script lang="ts">
    import { cardsToPlay, type PlayingHand } from "#lib/playView.ts";
    import {
        cardIsUnderWay,
        playTalk,
        resetPlayTalk,
        sendCard,
        settleLift,
        tapCard,
    } from "#lib/table/playTalk.svelte.ts";
    import type { Table } from "../../routes/(start)/tables.ts";

    let {
        id,
        table,
        playing = $bindable(),
        note = $bindable(),
    }: { id: string; table: Table; playing?: PlayingHand | undefined; note: string } = $props();

    const legal = $derived(cardsToPlay(table));
    const tell = (text: string): void => {
        note = text;
    };

    $effect(() => {
        settleLift(table);
    });

    $effect(() => resetPlayTalk);

    // The lifted card and the play live in the table's play talk; the hand on the table draws them through the page.
    $effect(() => {
        playing =
            legal === null
                ? undefined
                : {
                      legal,
                      lifted: playTalk.lifted,
                      disabled: cardIsUnderWay(table),
                      tap: (card) => {
                          tapCard(id, table, card, tell);
                      },
                      play: (card) => sendCard(id, table, card, tell),
                  };
    });
</script>
