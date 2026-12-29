<script lang="ts">
    import { TurnState, type KitWords } from "overnightworks-design";
    import { marks } from "#lib/table/anchors.ts";
    import AnswerMarks from "#lib/table/AnswerMarks.svelte";
    import OpenTag from "#lib/table/OpenTag.svelte";
    import { positionWord, roleWord, ThinkingMark, type ChairScene, type Pile } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import Cowbell from "#lib/ui/Cowbell.svelte";
    import { words } from "#lib/words.ts";

    // One chair with who sits on it. The group's name tells every fact; what stands inside draws the same facts for the
    // eye, so beside the name on the plate it is hidden from a screen reader. The plate holds who sits there and, for a
    // chair that is away, the word; the marks of the hand stand beside it. A free chair the viewer may take is one key
    // over the whole chair; one she may not take says so; a viewer who sits has two keys on it, one to invite to the
    // table and one, while the server shows the agents control, to call an agent. What the chair says in the auction,
    // or that it pushed, stands in a bubble, and an out chair is greyed with a cross. The tricks the sitter has taken
    // lie beside the chair, one back each, and the one that holds the last trick wears a brass rim. The Kontra or Re
    // word the sitter said stands as a stamp at the portrait until the hand ends. From the auction's end through the
    // result the chair names its role, the declarer's in gold and the defenders' outlined. A chair carries its answer
    // to a question to the table as marks, and the cards it holds open lie face up in place of its backs; the viewer's
    // own chair says only that they lie open. The places are marked that the moments which move a card need: where a
    // card leaves the cards the chair holds hidden, each of their backs, which is the piece a moment carries too, each
    // card it holds open, and the top card a trick becomes as it arrives on the pile; the portrait is the chair itself,
    // which a throw leaves from. An agent whose runner states that its model works on a turn looks from side to side,
    // for as long as the statement's seconds last, and the chair's name says so for as long; why an agent's turns do
    // not answer stands under its name as the kit's part, in the kit's words. From the first result on the sitter's
    // total lies under the name on a small beer coaster, a key that knocks it on the table; beside it stands the bell
    // while this page may nudge the chair. While a nudge rings, a cowbell hangs over the portrait and the line the
    // nudged one grumbles is said beside the chair. The stamp, the cowbell and the coaster are marked as the parts the
    // chair's moments move. A chair the call placed is see-through: its portrait, which a call tells its video's box,
    // draws nothing, so the video lies bare in it. In a call's frame each portrait is the chair's window, beside which
    // everything else of the chair stands.
    const {
        chair,
        seeThrough,
        pile,
        agentsCallable,
        onsit,
        oninvite,
        oncallagent,
        ontap,
        onnudge,
        kitWords,
    }: {
        chair: ChairScene;
        seeThrough: boolean;
        pile: Pile | null;
        agentsCallable: boolean;
        onsit: () => void;
        oninvite: () => void;
        oncallagent: () => void;
        ontap: () => void;
        onnudge: () => void;
        kitWords: KitWords;
    } = $props();

    const sitter = $derived(chair.sitter);
    const self = $derived({ role: "chair", seat: chair.seat } as const);
    const away = $derived(sitter.kind !== "free" && sitter.away);
    const keep = $derived(
        sitter.kind === "agent" && sitter.keepDays !== null ? kitWords["aiMark.keeps"](sitter.keepDays) : null,
    );
    const position = $derived(chair.hand === null ? null : positionWord(chair.hand.position));
    const gives = $derived(chair.hand?.dealer === true || chair.auction.gives);
    const backs = $derived(Array.from({ length: chair.faceDown ?? 0 }, (_, index) => index));
    const ownOpen = $derived(chair.mine && chair.open !== null);
    const stopped = $derived(sitter.kind === "agent" ? sitter.stopped : null);
    const thinking = new ThinkingMark();
    const name = $derived((thinking.shows ? chair.thinkingName : null) ?? chair.name);

    $effect(() => {
        thinking.take(sitter.kind === "agent" ? sitter.thinking : null);
    });

    $effect(() => () => {
        thinking.stop();
    });
</script>

<div
    class="chair"
    role="group"
    aria-label={name}
    data-place={chair.place}
    data-seat={chair.seat}
    data-see-through={seeThrough ? "" : undefined}
    data-turn={chair.onTurn}
    data-mine={chair.mine}
    data-away={away}
    data-out={chair.auction.out}
    data-held={chair.held}
>
    {#if chair.place === "near"}
        <span class="pill" aria-hidden="true" {@attach marks({ role: "backdrop" })}></span>
    {/if}
    <span class="portrait" aria-hidden="true" {@attach marks(self)}>
        {#if chair.onTurn}
            <span class="halo"></span>
        {/if}
        {#if sitter.kind === "free"}
            <span class="free">
                {#if chair.free === "locked"}
                    <svg viewBox="0 0 24 24" focusable="false">
                        <rect x="5" y="10.5" width="14" height="10" rx="2.5" />
                        <path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 7 0v3" />
                    </svg>
                {:else if chair.free !== null}
                    <svg viewBox="0 0 24 24" focusable="false"><path d="M12 5v14M5 12h14" /></svg>
                {/if}
            </span>
        {:else if sitter.kind === "agent"}
            <svg class="agent" viewBox="0 0 100 100" focusable="false">
                <path class="agent-body" d="M50 6L88 28V72L50 94L12 72V28Z" />
                <rect class="agent-visor" x="24" y="38" width="52" height="24" rx="12" />
                <g class="agent-eyes" data-thinking={thinking.shows}>
                    <rect class="agent-eye" x="35" y="45" width="9" height="10" rx="4.5" />
                    <rect class="agent-eye" x="56" y="45" width="9" height="10" rx="4.5" />
                </g>
            </svg>
        {:else}
            <span class="avatar typed-name">{sitter.name.slice(0, 1)}</span>
        {/if}
        {#if chair.auction.word !== null}
            <span class="bubble"><span class="said">{chair.auction.word}</span></span>
        {:else if chair.pushed}
            <span class="bubble pushed">{words["table.push"]}</span>
        {/if}
    </span>
    <span class="card">
        <span class="who">
            <span class="plate">
                <b class="name" class:typed-name={chair.whoTyped}>{chair.who}</b>
                {#if sitter.kind === "agent"}
                    <span class="tag ki" aria-hidden="true">{words["table.chairAgent"]}</span>
                {/if}
                {#if away}
                    <span class="tag away" aria-hidden="true">{words["table.seatAway"]}</span>
                {/if}
            </span>
            {#if position !== null}
                <span class="tag pos" aria-hidden="true">
                    {position.slice(0, 1)}<span class="pos-rest">{position.slice(1)}</span>
                </span>
            {/if}
        </span>
        {#if stopped !== null}
            <span class="stopped"><TurnState outcome={stopped} words={kitWords} /></span>
        {/if}
        {#if chair.role !== null || keep !== null || gives || chair.onTurn || chair.auction.waits || chair.auction.out || chair.ready !== null || chair.marks.length > 0 || ownOpen}
            <span class="tags" aria-hidden="true">
                {#if chair.role !== null}
                    <span class="tag role" data-role={chair.role}>{roleWord(chair.role)}</span>
                {/if}
                {#if keep !== null}
                    <span class="tag keep">{keep}</span>
                {/if}
                {#if gives}
                    <span class="tag dealer">{words["table.dealer"]}</span>
                {/if}
                {#if chair.ready !== null}
                    <span class="tag ready" data-ready={chair.ready}>
                        {#if chair.ready}
                            <svg viewBox="0 0 24 24" focusable="false"><path d="M5 12.5l4.5 4.5L19 7" /></svg>
                        {:else}
                            <span class="dots"><i></i><i></i><i></i></span>
                        {/if}
                    </span>
                {/if}
                {#each chair.marks as mark, index (index)}
                    <AnswerMarks {mark} />
                {/each}
                {#if ownOpen}
                    <OpenTag />
                {/if}
                {#if chair.onTurn}
                    <span class="tag turn">{words["table.chairOnTurn"]}</span>
                {:else if chair.auction.out}
                    <span class="tag pass-mark">
                        <svg viewBox="0 0 24 24" focusable="false"><path d="M6 6l12 12M18 6L6 18" /></svg>
                    </span>
                {:else if chair.auction.waits}
                    <span class="tag waits">{words["table.waitsForYou"]}</span>
                {/if}
            </span>
        {/if}
        {#if chair.coaster !== null || chair.bell !== null}
            <span class="taps">
                {#if chair.coaster !== null}
                    <button
                        type="button"
                        class="tap coaster"
                        aria-label={chair.coaster.name}
                        onclick={ontap}
                        {@attach marks(self, "coaster")}
                    >
                        {chair.coaster.text}
                    </button>
                {/if}
                {#if chair.bell !== null}
                    <button type="button" class="tap bell" aria-label={chair.bell} title={chair.bell} onclick={onnudge}>
                        <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                            <path d="M6 17V11a6 6 0 0 1 12 0v6l1.5 1.5h-15z" />
                            <path d="M10 21.2a2.2 2.2 0 0 0 4 0" />
                        </svg>
                    </button>
                {/if}
            </span>
        {/if}
    </span>
    {#if chair.grumble !== null}
        <span class="rung" {@attach marks(self, "cowbell")}><Cowbell /></span>
        <span class="grumble">{chair.grumble}</span>
    {/if}
    {#if chair.free === "invite"}
        <span class="free-acts">
            <button type="button" class="free-act invite" onclick={oninvite}>
                {words["table.invite"]}
            </button>
            {#if agentsCallable}
                <button type="button" class="free-act call-agent" onclick={oncallagent}>
                    {words["table.callAgent"]}
                </button>
            {/if}
        </span>
    {/if}
    {#if chair.word !== null}
        <span
            class="seat-stamp"
            role="img"
            aria-label={chair.word.label}
            data-word={chair.word.kind}
            {@attach marks(self, "stamp")}
        >
            {chair.word.text}
        </span>
    {/if}
    {#if chair.free === "locked"}
        <span class="locked" role="img" aria-label={words["table.chairLocked"]}></span>
    {:else if chair.free === "take" || chair.free === "return"}
        <button type="button" class="take" aria-label={words["table.sitDown"]} onclick={onsit}></button>
    {/if}
    {#if pile !== null && (pile.tricks > 0 || pile.landing)}
        <span class="taken" aria-hidden="true">
            {#if pile.tricks > 0}
                <span class="pile" data-seat={chair.seat}>
                    {#each Array.from({ length: pile.tricks }, (_, index) => index) as level (level)}
                        <i class:rimmed={pile.rimmed && level === pile.tricks - 1}></i>
                    {/each}
                    <b>{pile.tricks}</b>
                </span>
            {/if}
            {#if pile.landing}
                <span class="arriving" {@attach marks({ role: "pile", seat: chair.seat })}></span>
            {/if}
        </span>
    {/if}
    {#if chair.open !== null && !chair.mine}
        <ul class="open-hand" aria-label={words["table.openForAll"]}>
            {#each chair.open as card (`${card.suit}-${card.rank}`)}
                <li {@attach marks({ role: "held", card })}><CardFace {card} /></li>
            {/each}
        </ul>
    {/if}
    {#if chair.faceDown !== null}
        <span class="backs" class:spent={backs.length === 0} aria-hidden="true">
            <i class="leaving" {@attach marks({ role: "backs", seat: chair.seat })}></i>
            {#each backs as index (index)}
                {@const back = { role: "back", seat: chair.seat, index } as const}
                <i {@attach marks(back)} {@attach marks(back, "card")}></i>
            {/each}
            {#if backs.length > 0}
                <b>{backs.length}</b>
            {/if}
        </span>
    {/if}
</div>
