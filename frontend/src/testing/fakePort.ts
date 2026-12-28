import type { Ambience, AudioPort, Voice } from "../lib/sound.ts";

// How long every recording of the stand-in port lasts.
export const RECORDING_SECONDS = 0.5;
// Waking the device plays one silent sample, which the stand-in counts as a start.
export const WAKING_SAMPLE_STARTS = 1;

export class FakePort implements AudioPort {
    readyNow = true;
    // A hidden window is ready only for a sound that was asked for there.
    hiddenWindow = false;
    // What each sound asked of the window: true for a sound that is wanted while it is hidden.
    askedWhenHidden: boolean[] = [];
    resumed = 0;
    loudness: number[] = [];
    played: { voice: Voice; afterSeconds: number }[] = [];
    // The patterns the device was asked to vibrate with.
    vibrations: (readonly number[])[] = [];
    loaded: string[] = [];
    spoken: { url: string; afterSeconds: number }[] = [];
    // The levels each ambience was set to.
    ambience: Record<Ambience, number[]> = { sea: [], pub: [] };

    get sea(): number[] {
        return this.ambience.sea;
    }

    ready(whenHidden: boolean): boolean {
        this.askedWhenHidden.push(whenHidden);
        return this.readyNow && (whenHidden || !this.hiddenWindow);
    }

    resume(): Promise<void> {
        this.resumed += 1;
        return Promise.resolve();
    }

    setLoudness(gain: number): void {
        this.loudness.push(gain);
    }

    playVoice(voice: Voice, afterSeconds: number): void {
        this.played.push({ voice, afterSeconds });
    }

    loadRecordings(urls: readonly string[]): Promise<void> {
        this.loaded.push(...urls);
        return Promise.resolve();
    }

    recordingSeconds(): number {
        return RECORDING_SECONDS;
    }

    playRecording(url: string, afterSeconds: number): number {
        this.spoken.push({ url, afterSeconds });
        return RECORDING_SECONDS;
    }

    setAmbience(ambience: Ambience, level: number): void {
        this.ambience[ambience].push(level);
    }
}
