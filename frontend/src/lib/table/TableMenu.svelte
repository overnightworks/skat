<script module lang="ts">
    /** What a running table adds to the menu: standing, its link and its rules, and the game group the table offers. */
    export interface TableRows {
        seated: boolean;
        framed: boolean;
        handRuns: boolean;
        rules: readonly RuleRow[];
        game: GameRows;
        agents: AgentsScene;
        onstand: () => void;
        oncopy: () => void;
        onshorten: () => void;
        onplayopen: () => void;
        ongiveup: () => void;
        onabort: () => void;
        onendseries: () => void;
    }
</script>

<script lang="ts">
    import type { KitWords } from "overnightworks-design";
    import { closeOnEscape } from "#lib/closeOnEscape.ts";
    import type { RuleRow } from "#lib/tableRules.ts";
    import AccountMark from "#lib/ui/AccountMark.svelte";
    import { readAccount } from "#lib/ui/account.svelte.ts";
    import AgentsMark from "#lib/ui/AgentsMark.svelte";
    import CopyLinkKey from "#lib/ui/CopyLinkKey.svelte";
    import { menuPanelWidth } from "#lib/ui/menuWidth.ts";
    import SkatAccountMenu from "#lib/ui/SkatAccountMenu.svelte";
    import { words } from "#lib/words.ts";
    import AgentsList from "./AgentsList.svelte";
    import { agentsPanel, openAgentsPanel, resetAgentsPanel } from "./agentsPanel.svelte.ts";
    import AnchoredPanel from "./AnchoredPanel.svelte";
    import LookSwitch from "./LookSwitch.svelte";
    import type { GameRows } from "./request.ts";
    import RulesSheet from "./RulesSheet.svelte";
    import type { AgentsScene } from "./scene.ts";
    import TwoTapKey from "./TwoTapKey.svelte";

    // The shell of the table's menu on a look that draws the whole surface: its key, and the panel with the rows every
    // table has: standing, while the viewer sits, the switch back to today's surface, the table's link and rules, the
    // agents row while the server shows the agents control, the game group while the table offers one of its rows, and at
    // its foot the account with the legal links. A page without a running table has no table's rows. The class names are
    // the look's hooks.
    const { table, kitWords }: { table: TableRows | null; kitWords: KitWords } = $props();

    let open = $state(false);
    let rulesOpen = $state(false);
    let accountOpen = $state(false);
    let shell: HTMLDivElement | undefined;
    let key: HTMLButtonElement | undefined = $state();
    let viewportWidth = $state(0);

    // The agents panel's facts belong to the running table the menu shows: they go with it.
    const running = $derived(table !== null);
    $effect(() => {
        if (running) return resetAgentsPanel;
    });
</script>

<svelte:window
    bind:innerWidth={viewportWidth}
    onpointerdown={(event: PointerEvent) => {
        if (!shell?.contains(event.target as Node)) {
            open = false;
            accountOpen = false;
        }
    }}
/>

<div class="table-menu" bind:this={shell}>
    <button
        bind:this={key}
        type="button"
        class="menu-key"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={words["table.menu"]}
        onclick={() => {
            open = !open;
            accountOpen = false;
        }}
    >
        <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <circle cx="5.5" cy="12" r="1.9" />
            <circle cx="12" cy="12" r="1.9" />
            <circle cx="18.5" cy="12" r="1.9" />
        </svg>
    </button>
    {#if open}
        <div
            class="menu-panel"
            role="dialog"
            aria-label={words["table.menu"]}
            {@attach closeOnEscape(() => (open = false))}
        >
            {#if table?.seated}
                <TwoTapKey
                    class="row stand"
                    idle={words["table.standUp"]}
                    armedWord={words["table.standUpArmed"]}
                    arms={table.handRuns}
                    onconfirm={() => {
                        open = false;
                        table.onstand();
                    }}
                />
            {/if}
            <LookSwitch rowClass="row look-switch" />
            {#if table !== null}
                <!-- A call hands its own link round, so a seated person in its frame is offered none; a watcher is. -->
                {#if !(table.framed && table.seated)}
                    <CopyLinkKey
                        oncopy={() => {
                            open = false;
                            table.oncopy();
                        }}
                    />
                {/if}
                {#if table.agents.shown}
                    <button
                        type="button"
                        class="row agents"
                        onclick={() => {
                            open = false;
                            openAgentsPanel();
                        }}
                    >
                        <AgentsMark />
                        <span class="label">{words["table.agents"]}</span>
                    </button>
                {/if}
                <button
                    type="button"
                    class="row rules"
                    onclick={() => {
                        open = false;
                        rulesOpen = true;
                    }}
                >
                    <svg
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="2"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        aria-hidden="true"
                    >
                        <path d="M9 6.5h11M9 12h11M9 17.5h11" />
                        <path d="M4 6.5h.01M4 12h.01M4 17.5h.01" />
                    </svg>
                    <span class="label">{words["rules.title"]}</span>
                </button>
            {/if}
            {#if table !== null && (table.game.shorten || table.game.playOpen || table.game.giveUp || table.game.abort || table.game.endSeries)}
                {@const game = table.game}
                <h3 class="menu-section">{words["table.menuGame"]}</h3>
                {#if game.shorten}
                    <button
                        type="button"
                        class="row shorten"
                        disabled={game.busy}
                        onclick={() => {
                            open = false;
                            table.onshorten();
                        }}
                    >
                        <span class="label">{words["table.shorten"]}</span>
                    </button>
                {/if}
                {#key game.version}
                    {#if game.playOpen}
                        <TwoTapKey
                            class="row play-open"
                            idle={words["table.playOpen"]}
                            armedWord={words["table.playOpenSure"]}
                            disabled={game.busy}
                            onconfirm={() => {
                                open = false;
                                table.onplayopen();
                            }}
                        />
                    {/if}
                    {#if game.giveUp}
                        <TwoTapKey
                            class="row give-up danger"
                            idle={words["table.giveUp"]}
                            armedWord={words["table.giveUpSure"]}
                            disabled={game.busy}
                            onconfirm={() => {
                                open = false;
                                table.ongiveup();
                            }}
                        />
                    {/if}
                {/key}
                {#if game.endSeries}
                    <TwoTapKey
                        class="row end-series"
                        idle={words["table.endSeries"]}
                        armedWord={words["table.endSeriesSure"]}
                        disarmOnOtherTap={false}
                        disabled={game.busy}
                        onconfirm={() => {
                            open = false;
                            table.onendseries();
                        }}
                    />
                {/if}
                {#if game.abort}
                    <TwoTapKey
                        class="row abort danger"
                        idle={words["table.abort"]}
                        armedWord={words["table.abortSure"]}
                        disarmOnOtherTap={false}
                        disabled={game.busy}
                        onconfirm={() => {
                            open = false;
                            table.onabort();
                        }}
                    />
                {/if}
            {/if}
            <button
                type="button"
                class="row account"
                onclick={() => {
                    open = false;
                    accountOpen = true;
                    void readAccount();
                }}
            >
                <AccountMark />
                <span class="label">{words["account.title"]}</span>
            </button>
        </div>
    {/if}
    {#if accountOpen}
        <div
            class="menu-panel account-panel"
            role="dialog"
            aria-label={words["account.title"]}
            {@attach closeOnEscape(() => (accountOpen = false))}
        >
            <SkatAccountMenu
                {kitWords}
                onAccountOpen={() => {
                    accountOpen = false;
                }}
            />
        </div>
    {/if}
    {#if table !== null}
        <RulesSheet rows={table.rules} bind:open={rulesOpen} opener={() => key} />
        <!-- The list stays mounted while its panel is closed: whether the server shows it decides the row and a free chair's key. -->
        <AnchoredPanel
            anchor={key}
            bind:open={agentsPanel.open}
            side="below"
            width={menuPanelWidth(viewportWidth)}
            title={words["table.agents"]}
        >
            <div class="sound-head">
                <AgentsMark />
                {words["table.agents"]}
            </div>
            <div class="sound-body">
                <AgentsList
                    tableId={table.agents.tableId}
                    streamedVersion={table.agents.streamedVersion}
                    seatedAgents={table.agents.seatedAgents}
                    watchers={table.agents.watchers}
                    stopped={table.agents.stopped}
                    {kitWords}
                    open={open || agentsPanel.open}
                    bind:shown={agentsPanel.shown}
                />
            </div>
        </AnchoredPanel>
    {/if}
</div>
