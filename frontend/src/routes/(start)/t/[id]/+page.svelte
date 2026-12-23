<script lang="ts">
    import { onMount } from "svelte";
    import { goto } from "$app/navigation";
    import { resolve } from "$app/paths";
    import { page } from "$app/state";
    import type { PageProps } from "./$types";
    import { chairMarks, decidingMarks, decidingPlaque, PASSED_IN_MARKS, passedInScene } from "#lib/auctionMarks.ts";
    import { abortView } from "#lib/abort.ts";
    import { grumblingAt, ring, stopRinging } from "#lib/bell.svelte.ts";
    import { tableShowing, type Presenter } from "#lib/closingHand.ts";
    import { springsUp, stampBetween } from "#lib/cues.ts";
    import { browserCallHost, callStartAddress, readCallOrigin } from "#lib/callFrame.ts";
    import {
        answerGiveUp,
        giveUpAsk,
        giveUpView,
        openCardsMark,
        requestEndedNotice,
        type GiveUpAnswer,
    } from "#lib/giveUp.ts";
    import { firstCardWait, keyWord, type Stamp } from "#lib/kontra.ts";
    import { handWaits, lockedChairs, seatNotice } from "#lib/openChair.ts";
    import {
        bidLineOfGameDeclaredInTheStage,
        gameInPlay,
        openCardsOf,
        playingOf,
        sideNames,
        type PlayingHand,
    } from "#lib/playView.ts";
    import { ramschMarks, ramschPlaque } from "#lib/ramschView.ts";
    import {
        resultOnStage,
        returnsToLobby,
        seriesCountText,
        seriesEndView,
        seriesOver,
        standingsView,
        stopOffered,
    } from "#lib/series.ts";
    import { declaredResult, ramschResultView, resultView, weiterBar, withMinus } from "#lib/result.ts";
    import { AiMark, Marked } from "overnightworks-design";
    import AgentSparkle from "#lib/ui/AgentSparkle.svelte";
    import AnswerMarks from "#lib/table/AnswerMarks.svelte";
    import AskPlaque from "#lib/table/AskPlaque.svelte";
    import AwayMark from "#lib/ui/AwayMark.svelte";
    import CallKey from "#lib/ui/CallKey.svelte";
    import BackFan from "#lib/ui/BackFan.svelte";
    import DecidingPlaque from "#lib/ui/DecidingPlaque.svelte";
    import OpenHand from "#lib/ui/OpenHand.svelte";
    import OpenTag from "#lib/table/OpenTag.svelte";
    import DealerMark from "#lib/ui/DealerMark.svelte";
    import DeclarerMark from "#lib/ui/DeclarerMark.svelte";
    import CardCountTag from "#lib/ui/CardCountTag.svelte";
    import CardDeck from "#lib/ui/CardDeck.svelte";
    import CardSprite from "#lib/ui/CardSprite.svelte";
    import DeclareControls from "#lib/ui/DeclareControls.svelte";
    import BidControls from "#lib/ui/BidControls.svelte";
    import FaceDownSkat from "#lib/ui/FaceDownSkat.svelte";
    import FreeChairTile from "#lib/ui/FreeChairTile.svelte";
    import LockedChairTile from "#lib/ui/LockedChairTile.svelte";
    import KontraKey from "#lib/ui/KontraKey.svelte";
    import KontraLines from "#lib/ui/KontraLines.svelte";
    import NudgeBell from "#lib/ui/NudgeBell.svelte";
    import OwnHand from "#lib/ui/OwnHand.svelte";
    import PassMark from "#lib/ui/PassMark.svelte";
    import PlayControls from "#lib/ui/PlayControls.svelte";
    import PushControls from "#lib/ui/PushControls.svelte";
    import PointsBar from "#lib/ui/PointsBar.svelte";
    import RamschMarks from "#lib/ui/RamschMarks.svelte";
    import RamschPlaque from "#lib/ui/RamschPlaque.svelte";
    import RamschResultCard from "#lib/ui/RamschResultCard.svelte";
    import ResultCard from "#lib/ui/ResultCard.svelte";
    import SeatNoticeLine from "#lib/ui/SeatNoticeLine.svelte";
    import SeriesEnd from "#lib/ui/SeriesEnd.svelte";
    import SitQuestion from "#lib/ui/SitQuestion.svelte";
    import TakenNotice from "#lib/ui/TakenNotice.svelte";
    import SoundButton from "#lib/table/SoundButton.svelte";
    import ThrownEmotes from "#lib/ui/ThrownEmotes.svelte";
    import StyleScene from "#lib/ui/StyleScene.svelte";
    import TrickPile from "#lib/ui/TrickPile.svelte";
    import WaitingLine from "#lib/ui/WaitingLine.svelte";
    import WaitingPlaque from "#lib/ui/WaitingPlaque.svelte";
    import TrickStage from "#lib/ui/TrickStage.svelte";
    import TableBar from "#lib/ui/TableBar.svelte";
    import MenuKey from "#lib/ui/MenuKey.svelte";
    import TableMenu from "#lib/ui/TableMenu.svelte";
    import WeiterKey from "#lib/ui/WeiterKey.svelte";
    import SpeechBubble from "#lib/ui/SpeechBubble.svelte";
    import { bockLine } from "#lib/tableRules.ts";
    import { currentSettings, motionInForce } from "#lib/settings.svelte.ts";
    import {
        chairMoving,
        isDealing,
        receiveOnStage,
        resetStage,
        stageMoves,
        tellOnStage,
        trickIsMoving,
    } from "#lib/stage.svelte.ts";
    import { lookOf, lookUnderConstruction } from "#lib/looks/registry.ts";
    import {
        answerQuestion,
        chairTalk,
        copyLinkAndSay,
        dropQuestion,
        resetChairTalk,
        sendSeatCommand,
        settleQuestion,
        standFromTable,
        tapFreeChair,
    } from "#lib/table/chairTalk.svelte.ts";
    import { auctionEnded, auctionWon, resetAuctionWon } from "#lib/table/auctionWon.svelte.ts";
    import { nameIn, typedNameIn } from "#lib/table/auction.ts";
    import { viewerIsOnTurn } from "#lib/table/chairs.ts";
    import { askedChair } from "#lib/table/choice.ts";
    import { connection } from "#lib/table/connection.svelte.ts";
    import { lobbyWaiting } from "#lib/table/lobbyKey.svelte.ts";
    import { tableIntents } from "#lib/table/intents.ts";
    import { faceOf } from "#lib/table/pageState.ts";
    import {
        resetResultMoment,
        resultAppeared,
        resultGone,
        resultMoment,
        stillTrickShown,
    } from "#lib/table/resultMoment.svelte.ts";
    import { resetStepSent, stepIsUnderWay, sendStep } from "#lib/table/stepSent.svelte.ts";
    import { resetSeatNote, seatNote as standingSeatNote, tellSeats } from "#lib/table/seatNote.svelte.ts";
    import { bidsSaid, resetBidsSaid, tellBidsSaid } from "#lib/table/bidsSaid.svelte.ts";
    import { playedThisHand, resetPlayedThisHand, tellPlayedThisHand } from "#lib/table/playedThisHand.svelte.ts";
    import { seatRefusalLine } from "#lib/seatRefusal.ts";
    import SeatRefusalText from "#lib/ui/SeatRefusalText.svelte";
    import { marks as anchorMark } from "#lib/table/anchors.ts";
    import { call } from "#lib/table/call.svelte.ts";
    import CallSeats from "#lib/table/CallSeats.svelte";
    import Surface from "#lib/table/Surface.svelte";
    import { beatOf, receiveReactions, resetReactions, tapCounts } from "#lib/tableReactions.svelte.ts";
    import { armSound, soundForCues } from "#lib/tableSound.ts";
    import { tableStyle } from "#lib/tableStyle.svelte.ts";
    import { words } from "#lib/words.ts";
    import TableClosed from "./TableClosed.svelte";
    import {
        answerAbort,
        answerSeriesEnd,
        bidLineWhileDeclaring,
        drawingOrder,
        gameLabel,
        isSuitGame,
        positionWord,
        readGameSheet,
        readTable,
        streamedAgentFactsAfter,
        stopPlaying,
        watchTable,
        type AbortAnswer,
        type SeriesEndAnswer,
        type Options,
        type Outcome,
        type Picking,
        type Table,
    } from "../../tables.ts";
    import { nudgedNote } from "../../nudge.ts";
    import { weiter } from "../../seriesCommands.ts";
    import { reactionName, reactionsBetween } from "../../reaction.ts";

    const { data }: PageProps = $props();
    // The route has an [id] segment, so the parameter is always present.
    const id = $derived(page.params.id as string);
    const intents = $derived(tableIntents(id));
    const look = $derived(lookOf(tableStyle()));
    let outcome = $state<Outcome | null>(null);
    const face = $derived(faceOf(outcome));
    // The newest table the stream brought, shown or not: the call follows who sits there, not the paced table.
    let newestTable = $state<Table | null>(null);
    let rulesOpen = $state(false);
    let seriesOpen = $state(false);
    // The declarer's put-back and the Ramsch's stage each pick two cards; a table has only one of them at a time.
    let declarePicking = $state<Picking | undefined>();
    let pushPicking = $state<Picking | undefined>();
    const picking = $derived(declarePicking ?? pushPicking);
    let playing = $state<PlayingHand | undefined>();
    // The latest word said at this table in the running hand, which the stamp shows for a moment.
    let stamp = $state<Stamp | null>(null);
    // The version of the latest streamed table, which the control that calls agents follows.
    let streamedVersion = $state<number | null>(null);
    // How many people watch without a chair, which the agents list follows while it is open.
    let streamedWatchers = $state(0);
    const seatNote = $derived(standingSeatNote());
    // Which agents sit where, so a wake that folds one leaving and another sitting still changes it.
    let seatedAgents = $state("");

    const presentTable: Presenter = (previous, table, cues, closing, saidWithinSeconds) => {
        const agentFacts = streamedAgentFactsAfter(
            { version: streamedVersion, watchers: streamedWatchers, seated: seatedAgents },
            previous,
            table,
        );
        streamedVersion = agentFacts.version;
        streamedWatchers = agentFacts.watchers;
        seatedAgents = agentFacts.seated;
        const nudged = previous === undefined ? null : nudgedNote(previous, table);
        tellSeats(requestEndedNotice(cues, table.chairs) ?? seatNotice(cues, table) ?? nudged, table);
        settleQuestion(table);
        stamp = stampBetween(previous, table) ?? stamp;
        soundForCues(cues, table, saidWithinSeconds);
        receiveReactions(reactionsBetween(previous, table));
        tellBidsSaid(previous, cues);
        tellPlayedThisHand(previous, cues);
        for (const cue of cues) {
            if (cue.kind === "nudged") {
                ring(cue);
            } else if (cue.kind === "result-appeared") {
                resultAppeared(cue.ordinal);
            } else if (cue.kind === "auction-ended") {
                auctionEnded();
            }
        }
        if (table.result === null) resultGone();
        outcome = { kind: "table", table };
        if (returnsToLobby(previous, table)) void goto(resolve("/(start)"));
        // The stage may show the result at once, so nothing of this table is set after it.
        receiveOnStage(previous, cues, closing);
    };

    const tables = tableShowing(
        presentTable,
        (ordinal) => readGameSheet(id, ordinal),
        stageMoves,
        stillTrickShown,
        tellOnStage,
    );

    // SvelteKit keeps this component when the address changes from one table to another.
    $effect(() => {
        outcome = null;
        newestTable = null;
        connection.reset();
        lobbyWaiting.count = 0;
        resetAuctionWon();
        resetResultMoment();
        resetStepSent();
        streamedVersion = null;
        resetSeatNote();
        resetChairTalk();
        stamp = null;
        resetBidsSaid();
        resetPlayedThisHand();
        resetStage();
        stopRinging();
        resetReactions();
        let current = true;
        let stopWatching = (): void => {};
        void readTable(id).then((answer) => {
            if (!current) return;
            outcome = answer;
            newestTable = answer.kind === "table" ? answer.table : null;
            if (answer.kind === "table" && answer.table.ended === null) {
                tables.begin(answer.table);
                stopWatching = watchTable(
                    id,
                    (table) => {
                        newestTable = table;
                        tables.show(table);
                    },
                    (count) => {
                        lobbyWaiting.count = count;
                    },
                    (isConnected) => {
                        connection.set(isConnected);
                        if (!isConnected) {
                            tables.forget();
                            lobbyWaiting.count = 0;
                        }
                    },
                    (refusal) => {
                        if (refusal === "tooMany") {
                            connection.refuse();
                            return;
                        }
                        // No table has the id any more, and nothing reconnects to one.
                        outcome = { kind: "missing" };
                        connection.set(true);
                    },
                );
            }
        });
        // An answer for an address the person has left must not replace the current table.
        return () => {
            current = false;
            resetSeatNote();
            stopWatching();
            tables.end();
            resetStage();
            stopRinging();
            resetReactions();
        };
    });

    const seated = $derived(outcome?.kind === "table" && outcome.table.chairs.some((chair) => chair.is_mine));

    // The call's first valid greeting, which `call.greeted` tells, takes Skat's own bar away; a call that never greets leaves it.
    const callMode = call.framed;
    // The Anruf key stands in the bottom strip of a seated player, only where the call app's origin is configured, and not inside a call, which already is one.
    let callOrigin: string | null = $state(null);
    const callAddress = $derived(callOrigin === null ? null : callStartAddress(callOrigin, id));
    onMount(armSound);
    onMount(() => {
        if (callMode) return;
        void readCallOrigin(browserCallHost().fetch.bind(browserCallHost())).then((origin) => {
            callOrigin = origin;
        });
    });

    const refusalLine = $derived(seatRefusalLine(chairTalk.refusal, data.kitWords));
    const tapWeiter = (table: Table): Promise<void> => sendStep(table, weiter(id, table));
</script>

<svelte:head>
    <title
        >{outcome?.kind === "table" && viewerIsOnTurn(outcome.table)
            ? words["lobby.chipYourTurn"]
            : words["app.name"]}</title
    >
</svelte:head>

{#snippet factor({ text }: { text: string })}<b>{text}</b>{/snippet}

{#snippet tableMenu(place: "bar" | "strip")}
    {#if outcome?.kind === "table" && outcome.table.ended === null}
        {@const table = outcome.table}
        <TableMenu
            {id}
            {table}
            bind:note={chairTalk.note}
            {place}
            {callMode}
            {seated}
            styleOffered={seated && !resultOnStage(table) && keyWord(table) === null}
            oncopy={() => void copyLinkAndSay(id)}
            onrules={() => {
                rulesOpen = true;
            }}
            onseries={() => {
                seriesOpen = true;
            }}
            count={call.greeted ? seriesCountText(table) : null}
            onstand={() => {
                standFromTable(table);
            }}
            {streamedVersion}
            {seatedAgents}
            watchers={streamedWatchers}
            kitWords={data.kitWords}
        />
    {:else if outcome !== null}
        <MenuKey {place} kitWords={data.kitWords} />
    {/if}
{/snippet}

{#if callMode}
    <CallSeats tableId={id} {outcome} newest={newestTable} />
{/if}
{#if currentSettings().newLook && face !== null}
    <Surface look={lookUnderConstruction} {face} kitWords={data.kitWords} {streamedVersion} {seatedAgents} />
{:else}
    <div
        class="room"
        class:framed={callMode}
        class:dealing={isDealing()}
        data-theme="dark"
        data-motion={motionInForce()}
        data-style={tableStyle()}
    >
        <div class="room-paint" aria-hidden="true" {@attach anchorMark({ role: "backdrop" })}></div>
        <StyleScene style={outcome?.kind === "table" ? outcome.table.style : null} />
        <CardSprite />
        <TableBar
            {callMode}
            greeted={call.greeted}
            attention={lobbyWaiting.count}
            connected={connection.connected}
            bind:rulesOpen
            bind:seriesOpen
            live={outcome?.kind === "table" && outcome.table.ended === null
                ? {
                      id,
                      version: outcome.table.version,
                      watchers: outcome.table.watchers,
                      options: outcome.table.options as Options,
                      bock: outcome.table.bock,
                      count: seriesCountText(outcome.table),
                  }
                : null}
        >
            {#snippet menu()}
                {@render tableMenu("bar")}
            {/snippet}
        </TableBar>
        <main class="stage" class:stale={!connection.connected} class:after-drop={call.greeted}>
            {#if outcome?.kind === "table" && outcome.table.ended !== null}
                <TableClosed ended={outcome.table.ended} />
            {:else if outcome?.kind === "table"}
                {@const ownCards = outcome.table.hand?.own_cards ?? []}
                {@const declaredGame = outcome.table.hand?.declaring?.declaration?.game ?? null}
                <!-- A chair waits only on a seated viewer, and a seated viewer's chair always carries their name. -->
                {@const ownChair = outcome.table.chairs.find((chair) => chair.is_mine)}
                {@const ownInitial = String(ownChair?.occupant_name).slice(0, 1)}
                {@const bidLine = bidLineWhileDeclaring(outcome.table)}
                {@const inPlay = gameInPlay(outcome.table)}
                {@const ramsch = ramschPlaque(outcome.table)}
                {@const trick = playingOf(outcome.table)}
                {@const waits = handWaits(outcome.table.hand)}
                {@const locked = lockedChairs(outcome.table)}
                {@const wait = firstCardWait(outcome.table)}
                {@const turnSeat = waits || wait || trickIsMoving() ? undefined : inPlay?.playing.turn_seat}
                {@const seriesEnd = seriesEndView(outcome.table)}
                {@const declared = declaredResult(outcome.table)}
                {@const view = declared === null || seriesEnd.onStage ? null : resultView(outcome.table)}
                {@const ramschView = seriesEnd.onStage ? null : ramschResultView(outcome.table)}
                {@const standing = standingsView(outcome.table)}
                {@const onResult = resultOnStage(outcome.table)}
                {@const winners =
                    standing?.winnerSeats ??
                    new Set((view ?? ramschView)?.rows.filter((row) => row.won).map((row) => row.seat))}
                {@const current = outcome.table}
                {@const bar = weiterBar(outcome.table)}
                {@const passedIn =
                    standing === null ? passedInScene(outcome.table.passed_in, outcome.table.chairs) : null}
                {@const deciding = decidingPlaque(outcome.table, auctionWon.now)}
                {@const giveUp = giveUpView(outcome.table)}
                {@const abort = abortView(outcome.table)}
                {#if seriesEnd.ask !== null}
                    {@const table = outcome.table}
                    <AskPlaque
                        view={seriesEnd.ask}
                        disabled={stepIsUnderWay(table)}
                        onanswer={(answer: SeriesEndAnswer) => {
                            void sendStep(table, answerSeriesEnd(id, crypto.randomUUID(), answer));
                        }}
                    />
                {:else if onResult}
                    <!-- The card carries the game and the points, so the plaque stays out while a result stands. -->
                {:else if abort.ask !== null}
                    {@const table = outcome.table}
                    <AskPlaque
                        view={abort.ask}
                        disabled={stepIsUnderWay(table)}
                        onanswer={(answer: AbortAnswer) => {
                            void sendStep(table, answerAbort(id, crypto.randomUUID(), answer));
                        }}
                    />
                {:else if deciding !== null}
                    <DecidingPlaque {deciding} />
                {:else if bidLine !== null}
                    <div class="plaque">
                        <span>{bidLine}</span>
                    </div>
                {:else if ramsch !== null}
                    <RamschPlaque plaque={ramsch} />
                {:else if inPlay !== null}
                    {@const label = gameLabel(inPlay.declaration)}
                    {@const running = inPlay.playing.running_points}
                    {@const stageBid = bidLineOfGameDeclaredInTheStage(outcome.table)}
                    {#if giveUp !== null}
                        {@const table = outcome.table}
                        <AskPlaque
                            view={giveUpAsk(giveUp)}
                            disabled={stepIsUnderWay(table)}
                            onanswer={(answer: GiveUpAnswer) => {
                                void sendStep(table, answerGiveUp(id, table.version, crypto.randomUUID(), answer));
                            }}
                        >
                            {#if running !== null}
                                <PointsBar sides={sideNames(table.chairs, inPlay.declarerSeat)} points={running} />
                            {/if}
                        </AskPlaque>
                    {:else}
                        {@const bock = bockLine(outcome.table.bock)}
                        <div
                            class="plaque"
                            class:wide={label.announcement !== null}
                            class:counting={running !== null}
                            class:deciding={waits || wait !== null}
                        >
                            <span class="game">
                                {#if isSuitGame(inPlay.declaration.game)}
                                    <span class={`suit ${inPlay.declaration.game}`} aria-hidden="true">
                                        <svg viewBox="0 0 100 100">
                                            <use href={`#suit-${inPlay.declaration.game}`} />
                                        </svg>
                                    </span>
                                {/if}
                                {label.name}
                                {#if label.announcement !== null}
                                    <span class="announced">{label.announcement}</span>
                                {/if}
                            </span>
                            {#if stageBid !== null}
                                <span class="game pushes">{stageBid}</span>
                            {/if}
                            <KontraLines kontra={inPlay.playing.kontra} {wait} />
                            {#if waits}
                                <WaitingLine />
                            {/if}
                            {#if bock !== null}
                                <div class="bock-line"><Marked parts={bock} marked={{ factor }} /></div>
                            {/if}
                            {#if running !== null}
                                <PointsBar
                                    sides={sideNames(outcome.table.chairs, inPlay.declarerSeat)}
                                    points={running}
                                />
                            {/if}
                        </div>
                    {/if}
                {:else if !outcome.table.hand?.declaring}
                    <WaitingPlaque table={outcome.table} {passedIn} {waits} said={bidsSaid()} />
                {/if}
                <div class="felt-paint" aria-hidden="true" {@attach anchorMark({ role: "backdrop" })}></div>
                <div class="felt">
                    <look.renderer {look} scene={{ taps: tapCounts() }} {intents} />
                    <ThrownEmotes chairs={outcome.table.chairs} />
                </div>
                {#if standing !== null}
                    <SeriesEnd {id} table={outcome.table} view={standing} seat={sendSeatCommand} />
                {:else if view !== null}
                    <ResultCard
                        {view}
                        counts={declared?.ordinal === resultMoment.counted}
                        deciding={resultMoment.still?.ordinal === declared?.ordinal ? resultMoment.still : null}
                    />
                {:else if ramschView !== null}
                    <RamschResultCard view={ramschView} />
                {/if}
                <TrickStage
                    table={outcome.table}
                    playing={trick}
                    playedThisHand={playedThisHand()}
                    {turnSeat}
                    {stamp}
                />
                {@const dealerSeat = passedIn?.dealerSeat ?? outcome.table.hand?.dealer_seat}
                {@const auction = outcome.table.hand?.auction}
                {@const declaring = outcome.table.hand?.declaring}
                {#if outcome.table.hand !== null && trick === null}
                    <div class="skat-spot">
                        <FaceDownSkat count={outcome.table.hand.skat_count} />
                    </div>
                {:else if passedIn !== null}
                    <div class="skat-spot">
                        <CardDeck />
                    </div>
                {/if}
                <ul class="chairs">
                    {#each drawingOrder(outcome.table.chairs) as chair (chair.seat)}
                        {@const marks =
                            passedIn !== null
                                ? PASSED_IN_MARKS
                                : declaring
                                  ? decidingMarks(declaring, chair.seat, auctionWon.now, waits)
                                  : chairMarks(auction, chair.seat, ownChair?.seat, waits)}
                        {@const ramschMark = ramschMarks(current, chair.seat)}
                        {@const onTurn =
                            marks.turn || chair.seat === turnSeat || ramschMark.turn || wait?.owes(chair.seat)}
                        {@const openCards = openCardsOf(current, chair.seat)}
                        {@const held = giveUp?.cardsHeld === true || wait?.held(chair.seat)}
                        <li
                            class="chair"
                            class:mine={chair.is_mine}
                            class:away={chair.is_away}
                            class:out={marks.passed}
                            class:win={winners.has(chair.seat)}
                            class:turn={onTurn}
                            class:nudgeable={chair.nudge !== null}
                            class:shaken={grumblingAt(chair.seat) !== null}
                            data-seat={chair.seat}
                            data-moving={chairMoving(chair.seat)}
                            data-see-through={call.seeThrough.has(chair.seat) ? "" : undefined}
                        >
                            {#if chair.is_mine}
                                <span class="bar-pill" aria-hidden="true" {@attach anchorMark({ role: "backdrop" })}
                                ></span>
                            {/if}
                            {#if chair.occupant_name !== null}
                                <span
                                    class="tile"
                                    class:agent={chair.occupant_kind === "agent"}
                                    {@attach anchorMark({ role: "chair", seat: chair.seat })}
                                >
                                    {#if chair.occupant_kind === "agent"}
                                        <span class="orb" aria-hidden="true">
                                            <AgentSparkle />
                                        </span>
                                    {:else}
                                        <span class="initial typed-name" aria-hidden="true">
                                            {chair.occupant_name.slice(0, 1)}
                                        </span>
                                    {/if}
                                </span>
                                <span class="mark-row">
                                    {#if chair.hand !== null || passedIn !== null || onResult}
                                        {#if chair.seat === dealerSeat}
                                            <DealerMark />
                                        {/if}
                                        {#if chair.hand !== null}
                                            <span class="mark pos">{positionWord(chair.hand.position)}</span>
                                        {/if}
                                        {#if marks.declarer || chair.seat === (declared?.declarer_seat ?? inPlay?.declarerSeat)}
                                            <DeclarerMark won={marks.declarer === "won"} />
                                        {/if}
                                        <AnswerMarks
                                            mark={(giveUp?.marks ?? abort.marks).get(chair.seat) ??
                                                seriesEnd.marks.get(chair.seat) ??
                                                openCardsMark(current, chair.seat)}
                                        />
                                        <AnswerMarks mark={wait?.marks.get(chair.seat)} />
                                        {#if onTurn}
                                            <span class="mark turn" aria-hidden="true">
                                                <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                                                    <path d="M8 5l11 7-11 7z" />
                                                </svg>
                                            </span>
                                        {:else if marks.passed}
                                            <PassMark />
                                        {:else if marks.waits}
                                            <span class="mark waits" title={words["table.waitsForYou"]}>
                                                <span class="dot" aria-hidden="true">{ownInitial}</span>
                                                <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
                                            </span>
                                        {/if}
                                        <SpeechBubble
                                            bubble={grumblingAt(chair.seat) === null ? marks.bubble : null}
                                            initial={chair.occupant_name.slice(0, 1)}
                                            fresh={springsUp(bidsSaid(), chair.seat, marks.bubble)}
                                        />
                                        <RamschMarks marks={ramschMark} initial={chair.occupant_name.slice(0, 1)} />
                                        <NudgeBell
                                            {id}
                                            version={current.version}
                                            seat={chair.seat}
                                            name={chair.occupant_name}
                                            nudge={chair.nudge}
                                            grumble={grumblingAt(chair.seat)}
                                        />
                                    {/if}
                                    {#if onResult && !seriesEnd.onStage}
                                        <AnswerMarks mark={chair.ready ? "ready" : "unready"} />
                                    {/if}
                                    {#if chair.is_away}
                                        <AwayMark />
                                    {/if}
                                </span>
                            {:else if seated}
                                <span class="tile empty"></span>
                            {:else if locked.has(chair.seat)}
                                <LockedChairTile />
                            {:else}
                                <FreeChairTile
                                    ontap={() => {
                                        tapFreeChair(current, chair.seat);
                                    }}
                                />
                            {/if}
                            <TrickPile seat={chair.seat} playing={trick} />
                            <span class="plate">
                                <span class:typed-name={typedNameIn(chair) !== null}>
                                    {nameIn(chair)}
                                </span>{#if chair.occupant_kind === "agent"}<AiMark />{/if}{#if chair.is_away}<small
                                        class="away-note"
                                    >
                                        {words["table.seatAway"]}
                                    </small>{/if}
                            </span>
                            {#if chair.total !== null}
                                <button
                                    type="button"
                                    class="coaster"
                                    data-beat={beatOf("coaster")}
                                    aria-label={`${words[reactionName("coaster")]} ${withMinus(chair.total)}`}
                                    onclick={() => {
                                        intents.tap("coaster");
                                    }}
                                >
                                    {withMinus(chair.total)}
                                </button>
                            {/if}
                            {#if chair.hand !== null}
                                {#if openCards.length > 0}
                                    {#if chair.is_mine}
                                        <OpenTag />
                                    {:else}
                                        <OpenHand cards={openCards} game={declaredGame} dim={held} />
                                    {/if}
                                {:else if !chair.is_mine}
                                    <div class="fan-spot">
                                        <BackFan count={chair.hand.card_count} dim={chair.is_away || held} />
                                    </div>
                                {/if}
                                {#if !chair.is_mine && openCards.length === 0}
                                    <CardCountTag count={chair.hand.card_count} />
                                {/if}
                            {/if}
                        </li>
                    {/each}
                </ul>
                <DeclareControls {id} table={outcome.table} bind:picking={declarePicking} bind:note={chairTalk.note} />
                <PushControls {id} table={outcome.table} bind:picking={pushPicking} bind:note={chairTalk.note} />
                <PlayControls {id} table={outcome.table} bind:playing bind:note={chairTalk.note} />
                <BidControls table={outcome.table} />
                <div class="controls" class:held={giveUp?.cardsHeld === true || wait?.held(ownChair?.seat)}>
                    {#if ownCards.length > 0}
                        <OwnHand cards={ownCards} game={declaredGame} {picking} {playing} />
                    {/if}
                    <div class="actions" class:on-result={onResult}>
                        <KontraKey {id} table={outcome.table} bind:note={chairTalk.note} />
                        <WeiterKey
                            {bar}
                            watching={standing !== null}
                            newSeries={seriesOver(current)}
                            sent={stepIsUnderWay(current)}
                            ontap={() => tapWeiter(current)}
                            onstop={stopOffered(current)
                                ? () => sendStep(current, stopPlaying(id, crypto.randomUUID()))
                                : undefined}
                        />
                        {#if callMode && standing === null}
                            <SoundButton place="strip" />
                            {@render tableMenu("strip")}
                        {/if}
                        {#if seated && callAddress !== null}
                            <CallKey address={callAddress} />
                        {/if}
                    </div>
                    <p class="note" role="status">
                        {#if refusalLine !== null}<SeatRefusalText line={refusalLine} />{:else}{chairTalk.note}{/if}
                    </p>
                </div>
                {#if seatNote !== null}
                    <SeatNoticeLine notice={seatNote} />
                {:else if seriesEnd.refusal !== null}
                    <SeatNoticeLine notice={seriesEnd.refusal} below />
                {/if}
                {@const asked = askedChair(current, chairTalk.asking)}
                {#if asked !== undefined}
                    <SitQuestion
                        formerHolder={asked.former_holder_name}
                        onsit={() => {
                            answerQuestion(current, asked.seat);
                        }}
                        oncancel={dropQuestion}
                    />
                {/if}
                {#if chairTalk.taken !== null}
                    <TakenNotice name={chairTalk.taken} />
                {/if}
            {:else if outcome?.kind === "missing"}
                <TableClosed ended={null} />
            {:else if outcome?.kind === "failed"}
                <section class="panel" role="alert">
                    <h1>{words["table.loadFailed"]}</h1>
                    <p>{words["table.loadFailedHint"]}</p>
                </section>
            {/if}
        </main>
        <div class="reconnect" role="status" hidden={connection.connected}>
            <span class="spin"></span>{connection.sentence}
        </div>
    </div>
{/if}
