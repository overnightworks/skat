<script lang="ts">
    import { untrack } from "svelte";
    import { AgentControl, type AgentControlRefusal, type KitWords, type TurnOutcome } from "overnightworks-design";
    import { words } from "#lib/words.ts";
    import { followAgents, type AgentsControl, type AgentsFollower } from "../../routes/(start)/agents.ts";

    // The kit's list of the agents the viewer may call or send away, in the panel the table menu's „Agenten“ row opens.
    // `open` is the menu or the panel while either shows; `shown` tells the menu whether the server shows the control
    // to the viewer at all, and so whether the row stands.
    // `streamedVersion` is the version of the latest table the page's stream brought, null before the first: the first
    // one means the viewer has a stream on the table, which the control needs, and each later one is read only while
    // the menu is open or when the agents seated changed, which can show the list to an owner or take it away.
    // `stopped` is the outcome each seated agent states, by name, which the here row of the same name draws as the kit's
    // part; it is the chairs' own word, so a row follows the table without a read. Today's surface passes none.
    // `watchers` is how many people watch without a chair: an owner who comes to the table lists his agent without any
    // change of the table, so an open menu follows that count too.
    let {
        tableId,
        streamedVersion,
        seatedAgents,
        watchers,
        stopped = {},
        kitWords,
        open,
        shown = $bindable(),
    }: {
        tableId: string;
        streamedVersion: number | null;
        seatedAgents: string;
        watchers: number;
        stopped?: Readonly<Record<string, TurnOutcome>>;
        kitWords: KitWords;
        open: boolean;
        shown: boolean;
    } = $props();

    let control = $state<AgentsControl>({ shown: false, full: false, rows: [] });
    // The latest read failed: the rows of an earlier read offer actions that cannot work, so the line replaces
    // them until a read succeeds.
    let readFailed = $state(false);
    let refusal = $state<AgentControlRefusal | undefined>();
    // A read that no longer shows the control came while a refusal stands: the list stays until the person has read the
    // refusal.
    let hiddenUnderRefusal = false;
    let follower: AgentsFollower | undefined;
    let seatedAgentsAtLastTable: string | undefined;

    const rows = $derived(
        control.rows.map((row) =>
            row.state === "here" && Object.hasOwn(stopped, row.name) ? { ...row, turnState: stopped[row.name] } : row,
        ),
    );

    $effect(() => {
        shown = control.shown;
    });

    // The menu builds the scene `tableId` comes from anew on every change of the table, so a bare read of the prop would
    // restart the follower each time, drop the answer of a read on its way and leave no read to bring the list back.
    const followedTable = $derived(tableId);

    $effect(() => {
        const following = followAgents(
            followedTable,
            (answer) => {
                readFailed = false;
                hiddenUnderRefusal = !answer.shown && refusal !== undefined;
                if (hiddenUnderRefusal) return;
                control = answer;
            },
            (reason) => (refusal = reason ?? undefined),
            () => (readFailed = true),
        );
        follower = following;
        return () => {
            following.stop();
        };
    });

    // What the latest streamed table brought that can change the list, null before the first table.
    const streamedFacts = $derived(streamedVersion === null ? null : [streamedVersion, watchers]);

    $effect(() => {
        if (streamedFacts === null) return;
        const firstTable = seatedAgentsAtLastTable === undefined;
        const agentsChanged = seatedAgents !== seatedAgentsAtLastTable;
        seatedAgentsAtLastTable = seatedAgents;
        if (firstTable || agentsChanged || untrack(() => open)) void follower?.read();
    });

    // The menu or the panel opens on a list read anew; it closes on a refusal read, and a control the server stopped
    // showing while the refusal stood goes with it.
    $effect(() => {
        if (open) {
            void follower?.read();
            return;
        }
        refusal = undefined;
        if (!hiddenUnderRefusal) return;
        hiddenUnderRefusal = false;
        control = { shown: false, full: false, rows: [] };
    });
</script>

{#if readFailed}
    <div class="agents-list">
        <p class="empty" role="alert">{words["table.seriesListFailed"]}</p>
    </div>
{:else if control.shown}
    <div class="agents-list">
        <AgentControl
            {rows}
            full={control.full}
            onCall={(key) => void follower?.call(key)}
            onSendAway={(key) => void follower?.sendAway(key)}
            {refusal}
            words={kitWords}
        />
    </div>
{/if}
