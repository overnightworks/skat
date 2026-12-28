import type { Cue } from "./cues.ts";
import { EVERY_HAND_DEALT, table } from "./cues.fixtures.ts";
import { MOTION_SETS, type MotionSetId } from "./motionSets.ts";
import { SOUND_SETS, type SoundSetId } from "./soundSets.ts";
import { auctionWith } from "./table.fixtures.ts";
import { createTableSound, type TableSound } from "./tableSound.ts";
import type { FakePort } from "../testing/fakePort.ts";
import type { Card, Chair, Hand, LastTrick, Table } from "../routes/(start)/tables.ts";

export const OWN_SEAT = 1;
export const OTHER_SEAT = 2;
export const THIRD_SEAT = 3;
export const BID_EIGHTEEN: Cue = { kind: "bid-said", seat: OTHER_SEAT, word: { action: "bid", value: 18 } };
export const PASS: Cue = { kind: "bid-said", seat: OTHER_SEAT, word: { action: "pass", value: null } };
export const KONTRA_SAID: Cue = { kind: "word-said", said: { seat: OTHER_SEAT, word: "kontra" } };
const CARD: Card = { suit: "kreuz", rank: "king" };
export const TRICK: LastTrick = { cards: [CARD, CARD, CARD], leader_seat: OWN_SEAT, taker_seat: OTHER_SEAT };
const SETTINGS = { muted: false, volume: 70 };
export const FUNKELN_VOICES = 3;
export function cardPlayedBy(seat: number): Cue {
    return { kind: "card-played", seat, card: CARD };
}

export function tableSeenFrom(ownSeat: number): Table {
    const chairs = [OWN_SEAT, OTHER_SEAT, THIRD_SEAT].map((seat): Chair => ({
        seat,
        occupant_name: `player ${String(seat)}`,
        occupant_kind: "person",
        is_mine: seat === ownSeat,
        is_away: false,
        ready: false,
        total: null,
        hand: null,
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
    }));
    return {
        id: "a".repeat(32),
        version: 2,
        chairs,
        watchers: 0,
        reactions: [],
        offers: [],
        hand: null,
        result: null,
        passed_in: null,
        series: null,
        series_number: 1,
        aborted: null,
        options: null,
        style: null,
        bock: null,
        ended: null,
    };
}

/** The table as `ownSeat` sees it while its auction awaits a word. */
export function tableAwaitingAWord(ownSeat: number): Table {
    const dealt = table(2, EVERY_HAND_DEALT, { declaring: null });
    return { ...dealt, chairs: tableSeenFrom(ownSeat).chairs, hand: handAwaitingAnAnswer(dealt) };
}

function handAwaitingAnAnswer(dealt: Table): Hand {
    return { ...(dealt.hand as Hand), auction: auctionWith({ awaiting: "answer" }) };
}

export const RECORDING_OF = (key: string): string => `/voice/${key}.mp3`;

interface Options {
    motion?: MotionSetId;
    soundSet?: SoundSetId;
    voice?: boolean;
    muted?: boolean;
    background?: boolean;
    vibration?: boolean;
    /** The seconds the sound's clock shows; a sound that is not asked for the time stands at none. */
    now?: () => number;
}

export function soundAt(port: FakePort, options: Options = {}): TableSound {
    return createTableSound({
        port,
        settings: () => ({ ...SETTINGS, muted: options.muted ?? false }),
        turnInBackground: () => options.background ?? false,
        vibrationOn: () => options.vibration ?? false,
        vibrate: (pattern) => port.vibrations.push(pattern),
        soundSet: () => SOUND_SETS[options.soundSet ?? "leise"],
        motion: () => (options.motion === undefined ? undefined : MOTION_SETS[options.motion]),
        voiceOn: () => options.voice ?? false,
        recording: (key) => (key === "voice.supra" ? undefined : RECORDING_OF(key)),
        recordings: () => [RECORDING_OF("voice.kontra"), RECORDING_OF("voice.re")],
        now: options.now ?? (() => 0),
    });
}

export const loudest = (port: FakePort): number => Math.max(...port.played.map(({ voice }) => voice.gain));
export const earliest = (port: FakePort): number => Math.min(...port.played.map(({ voice }) => voice.at));
