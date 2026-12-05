import type { BidSaid, Cue } from "./cues.ts";
import { watchDeviceMotion } from "./deviceMotion.svelte.ts";
import { MOTION_SETS, type MotionSet } from "./motionSets.ts";
import { currentSettings, loadSettings, motionInForce, soundSettings } from "./settings.svelte.ts";
import { createSound, type Ambience, type AudioPort, type SoundSettings, type Sound, type Voice } from "./sound.ts";
import { SOUND_SETS, type SoundMoment, type SoundSet } from "./soundSets.ts";
import { gatherInstants } from "./takt/gather.ts";
import { landInstants } from "./takt/land.ts";
import { everyRecording, recordingOf, voiceKeysOf, type VoiceKey } from "./voice.ts";
import { createWebAudioPort } from "./webAudio.ts";
import { isTableObject, type Reaction } from "../routes/(start)/reaction.ts";
import type { Table } from "../routes/(start)/tables.ts";

/** A card another player lays sounds quieter than the player's own. */
const FOREIGN_CARD_GAIN = 0.65;
const OWN_CARD_GAIN = 1;
/** A person standing up sounds this much of a person sitting down. */
const STAND_UP_GAIN = 0.4;
/** Two cards of one update land on the felt together; heard together they sound as one. */
const MOMENT_STAGGER_SECONDS = 0.12;
/** The grumble follows the ring this far behind. */
const GRUMBLE_AFTER_THE_RING_SECONDS = 0.5;
const ARMING_EVENTS = ["pointerup", "keydown"] as const;
const MILLISECONDS = 1000;
/** One short buzz, for a device that can vibrate. */
const BUZZ_MILLISECONDS: readonly number[] = [40];

export interface TableSoundParts {
    readonly port: AudioPort;
    readonly settings: () => SoundSettings;
    /** Whether „Du bist dran“ also sounds while the window is hidden. */
    readonly turnInBackground: () => boolean;
    /** Whether „Du bist dran“ also vibrates the device. */
    readonly vibrationOn: () => boolean;
    readonly vibrate: (pattern: readonly number[]) => void;
    readonly soundSet: () => SoundSet;
    /** The set the cards move in, or nothing while they stand still. */
    readonly motion: () => MotionSet | undefined;
    /** Whether the player wants the bids and the words said. */
    readonly voiceOn: () => boolean;
    readonly recording: (key: VoiceKey) => string | undefined;
    /** Every recording of the page's language, which the voice fetches before it is needed. */
    readonly recordings: () => readonly string[];
    /** The seconds of a clock that never runs back. */
    readonly now: () => number;
}

export interface TableSound {
    /** Wakes the sound at every tap and key on the target; the returned function stops it. */
    arm(target: Pick<EventTarget, "addEventListener" | "removeEventListener">): () => void;
    /**
     * Sounds the cues and says their words. `saidWithinSeconds` is given for a word of a run, which the table tells in
     * updates of its own: such a word waits until the voice is free and stays unsaid when it would not end within those
     * seconds, which are without end for the run's last word.
     */
    forCues(cues: readonly Cue[], table: Table, saidWithinSeconds?: number): void;
    /** Sounds a reaction thrown at the table once the emote has landed or the object has made its first move. */
    forReaction(reaction: Reaction): void;
    /** Sounds the swept trick at the moment it begins to glide, when it has gathered. */
    forGlide(): void;
    /** Sounds and vibrates „Du bist dran“ for the viewer once the table shows it, after the moves of `cues` have landed. */
    forTurn(cues: readonly Cue[]): void;
    /** Vibrates the device once for a word of Kontra said now, at the instant its sound plays, while the player switched vibration on. */
    buzzForWord(): void;
    /** Sounds the chosen set's played card once, as the player's own card, for the player to hear what the choice sounds like. */
    preview(): Promise<void>;
    /** Fetches the recordings while the voice is on, so a word is said the moment its cue comes. */
    prepareVoice(): Promise<void>;
    /** Runs the ambience under the table while it is wanted, or lets it fade; it sounds only after a tap and follows the device's volume and mute. */
    ambience(wanted: Ambience | undefined): void;
}

interface Moment {
    readonly moment: SoundMoment;
    readonly gain: number;
}

// A „Weg“ springs up in a bubble only while the auction still awaits a word, so the one that ends it has none to tap.
function springsUpInABubble({ word }: BidSaid, table: Table): boolean {
    return word.action !== "pass" || (table.hand?.auction.awaiting ?? null) !== null;
}

// A cue without a sound maps to nothing: the table already shows what it tells.
function momentOf(cue: Cue, table: Table): Moment | undefined {
    switch (cue.kind) {
        case "card-played": {
            const own = table.chairs.some((chair) => chair.is_mine && chair.seat === cue.seat);
            return { moment: "card-played", gain: own ? OWN_CARD_GAIN : FOREIGN_CARD_GAIN };
        }
        case "bid-said":
            return springsUpInABubble(cue, table) ? { moment: "bid-said", gain: 1 } : undefined;
        case "word-said":
            return { moment: "word-said", gain: 1 };
        case "dealt":
            return { moment: "dealt", gain: 1 };
        case "result-appeared":
            return { moment: cue.won ? "result-won" : "result-lost", gain: 1 };
        case "chair-taken":
            return { moment: "chair-taken", gain: 1 };
        case "chair-stood":
            return { moment: "chair-stood", gain: STAND_UP_GAIN };
        case "chair-opened":
            return { moment: "chair-opened", gain: 1 };
        case "nudged":
            return { moment: "nudged", gain: 1 };
        default:
            return undefined;
    }
}

// From the cue to the moment the table shows it: a bubble has sprung, the stamp hits. A chair's own sound starts when it
// begins to move, so the set keeps that time. A card is not among them: its landing names the instant it touches the felt.
const LANDS_AFTER: Record<Exclude<Cue["kind"], "card-played">, (motion: MotionSet) => number> = {
    "bid-said": (motion) => motion.bidSpringsSeconds,
    "word-said": (motion) => motion.stampLandsSeconds,
    "game-announced": () => 0,
    "auction-ended": () => 0,
    "trick-taken": () => 0,
    "give-up-refused": () => 0,
    "shortening-refused": () => 0,
    "open-play-on": () => 0,
    "turn-came": () => 0,
    dealt: () => 0,
    "result-appeared": (motion) => motion.resultLandsSeconds,
    "chair-taken": () => 0,
    "chair-stood": () => 0,
    "chair-opened": () => 0,
    nudged: (motion) => motion.bellRingsSeconds,
};

function landsAfter(cue: Cue, motion: MotionSet | undefined): number {
    if (motion === undefined) return 0;
    return cue.kind === "card-played" ? landInstants(motion.land).impact : LANDS_AFTER[cue.kind](motion);
}

// A trick sounds its sweep as it leaves the middle, counted from its first move.
function glidesAfter(motion: MotionSet | undefined): number {
    if (motion === undefined) return 0;
    const { gathers, glides } = gatherInstants(motion.trick);
    return glides - gathers;
}

// The gains count up from the moment the result has risen, and tick as long as the set's count runs.
function countVoices(cues: readonly Cue[], set: SoundSet, motion: MotionSet | undefined): Voice[] {
    if (motion === undefined) return [];
    return cues
        .filter((cue) => cue.kind === "result-appeared" && cue.counts)
        .flatMap(() =>
            set.counts(1, motion.countSeconds).map((voice) => ({ ...voice, at: voice.at + motion.countStartsSeconds })),
        );
}

// The voices begin `seconds` later.
function shifted(voices: readonly Voice[], seconds: number): Voice[] {
    return voices.map((voice) => ({ ...voice, at: voice.at + seconds }));
}

type Landing = { cue: Cue; lands: number };

// The sounds of the cues that have one: each moment of one update staggers behind the one before it.
function momentVoices(landings: readonly Landing[], table: Table, set: SoundSet): Voice[] {
    return landings
        .flatMap(({ cue, lands }) => {
            const moment = momentOf(cue, table);
            return moment === undefined ? [] : [{ ...moment, lands }];
        })
        .flatMap(({ moment, gain, lands }, index) =>
            shifted(set.voices[moment](gain), lands + index * MOMENT_STAGGER_SECONDS),
        );
}

// The words of one update follow each other: a word starts once the word before it has been said, and `sayingEnds`
// is when the last has. Returns that moment.
function sayWords(
    sound: Pick<Sound, "speak">,
    recording: (key: VoiceKey) => string | undefined,
    landings: readonly Landing[],
    sayingStart: number,
    saidWithinSeconds: number | undefined,
): number {
    let sayingEnds = sayingStart;
    for (const { cue, lands } of landings) {
        const due = lands + (cue.kind === "nudged" ? GRUMBLE_AFTER_THE_RING_SECONDS : 0);
        for (const key of voiceKeysOf(cue)) {
            const url = recording(key);
            if (url !== undefined) sayingEnds = sound.speak(url, Math.max(due, sayingEnds), saidWithinSeconds);
        }
    }
    return sayingEnds;
}

// Wakes `wake` at every tap and key on the target; the returned function stops it.
function wakeOnTouch(
    target: Pick<EventTarget, "addEventListener" | "removeEventListener">,
    wake: () => void,
): () => void {
    const options = { capture: true, passive: true };
    for (const event of ARMING_EVENTS) target.addEventListener(event, wake, options);
    return () => {
        for (const event of ARMING_EVENTS) target.removeEventListener(event, wake, options);
    };
}

// A word's buzz comes at the instant its sound plays in the set the table moves in, and at once while it does not move.
function buzzAtTheWord({ vibrate }: Pick<TableSoundParts, "vibrate">, moving: MotionSet | undefined): void {
    const buzz = (): void => {
        vibrate(BUZZ_MILLISECONDS);
    };
    if (moving === undefined) buzz();
    else setTimeout(buzz, LANDS_AFTER["word-said"](moving) * MILLISECONDS);
}

export function createTableSound(parts: TableSoundParts): TableSound {
    const { motion, soundSet, recording, now, voiceOn } = parts;
    const sound = createSound(parts.port, parts.settings);
    // When the voice has said every word it was given, on the clock: the one owner the words of a run wait for.
    let saysUntil = 0;

    async function prepareVoice(): Promise<void> {
        if (voiceOn()) await sound.prepare(parts.recordings());
    }

    return {
        arm: (target) =>
            wakeOnTouch(target, () => {
                void sound.resume().then(prepareVoice);
            }),
        forCues(cues, table, saidWithinSeconds) {
            const set = soundSet();
            const moving = motion();
            const landings = cues.map((cue) => ({ cue, lands: landsAfter(cue, moving) }));
            const voices = [...momentVoices(landings, table, set), ...countVoices(cues, set, moving)];
            if (voices.length > 0) sound.play(voices);
            if (!voiceOn()) return;
            const asked = now();
            // A word of a run also follows what the voice still says, so the run never talks over itself.
            const sayingStart = saidWithinSeconds === undefined ? 0 : Math.max(0, saysUntil - asked);
            saysUntil = Math.max(
                saysUntil,
                asked + sayWords(sound, recording, landings, sayingStart, saidWithinSeconds),
            );
        },
        forReaction(reaction) {
            const moving = motion();
            const movesSeconds = isTableObject(reaction) ? moving?.objectMovesSeconds : moving?.emoteLandsSeconds;
            sound.play(shifted(soundSet().reactions(reaction, 1), movesSeconds ?? 0));
        },
        forGlide() {
            sound.play(shifted(soundSet().voices["trick-swept"](1), glidesAfter(motion())));
        },
        forTurn(cues) {
            const moving = motion();
            const lands = Math.max(0, ...cues.map((cue) => landsAfter(cue, moving)));
            sound.play(shifted(soundSet().voices["turn-came"](1), lands), { whenHidden: parts.turnInBackground() });
            if (parts.vibrationOn()) parts.vibrate(BUZZ_MILLISECONDS);
        },
        buzzForWord() {
            if (parts.vibrationOn()) buzzAtTheWord(parts, motion());
        },
        async preview() {
            await sound.resume();
            sound.play(soundSet().voices["card-played"](OWN_CARD_GAIN));
        },
        prepareVoice,
        ambience: (wanted) => {
            sound.ambience(wanted);
        },
    };
}

let shared: TableSound | undefined;

// Made at the first use: the page is prerendered, so nothing of the browser is read at import.
// The device's settings are read before the engine exists, whichever of the tap and the first cue comes first.
function pageSound(): TableSound {
    if (shared === undefined) {
        loadSettings();
        watchDeviceMotion();
        shared = createTableSound({
            port: createWebAudioPort(window),
            settings: soundSettings,
            turnInBackground: () => currentSettings().turnInBackground,
            vibrationOn: () => currentSettings().vibration,
            vibrate: (pattern) => {
                if ("vibrate" in window.navigator) window.navigator.vibrate(pattern);
            },
            soundSet: () => SOUND_SETS[currentSettings().soundSet],
            motion: () => {
                const id = motionInForce();
                return id === undefined ? undefined : MOTION_SETS[id];
            },
            voiceOn: () => currentSettings().voice,
            recording: recordingOf,
            recordings: everyRecording,
            now: () => performance.now() / MILLISECONDS,
        });
    }
    return shared;
}

/** Arms the page's sound at its first tap; the returned function disarms it. */
export function armSound(): () => void {
    return pageSound().arm(window);
}

/** Sounds the cues a table update brought; a word of a run has `saidWithinSeconds` for its voice. */
export function soundForCues(cues: readonly Cue[], table: Table, saidWithinSeconds?: number): void {
    pageSound().forCues(cues, table, saidWithinSeconds);
}

/** Sounds a reaction thrown at the table. */
export function soundForReaction(reaction: Reaction): void {
    pageSound().forReaction(reaction);
}

/** Sounds the trick that begins to glide to its taker's pile. */
export function soundForGlide(): void {
    pageSound().forGlide();
}

/** Sounds and vibrates the viewer's turn, which the stage shows after the moves of `cues` have landed. */
export function soundForTurn(cues: readonly Cue[]): void {
    pageSound().forTurn(cues);
}

/** Vibrates the device for a word of Kontra this page saw said, at the instant the word's sound plays. */
export function buzzForWord(): void {
    pageSound().buzzForWord();
}

/** Lets the player hear the sound set they just chose. */
export function previewSound(): Promise<void> {
    return pageSound().preview();
}

/** Runs the ambience the table `wanted`, none for undefined; every call re-reads the device's volume and mute. */
export function runAmbience(wanted: Ambience | undefined): void {
    pageSound().ambience(wanted);
}

/** Fetches the recordings of the voice once the player has switched it on. */
export function prepareVoice(): Promise<void> {
    return pageSound().prepareVoice();
}
