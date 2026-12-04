// Stands in for Web Audio in every browser context: nothing sounds, the clock stays at 0, and every voice
// the page starts is appended to window.voicesStarted as { kind, start, gain } for the test to read. A recording the
// page decodes and plays is appended to window.recordingsStarted as { url, start }, and window.recordingsDecoded counts the recordings the page decoded.
// The one-sample silent buffer a page plays when it wakes the output is no voice either: window.unlocks counts it, which is
// when a tap's work on the audio is done.
// The sea is no voice: window.seaStarts counts the looped sources the page started, and window.seaLevels lists the levels it faded the sea to.
(() => {
    const voicesStarted = [];
    window.voicesStarted = voicesStarted;
    const recordingsStarted = [];
    window.recordingsStarted = recordingsStarted;
    window.recordingsDecoded = 0;
    window.unlocks = 0;
    window.seaStarts = 0;
    window.seaLevels = [];

    // The bytes of a fetched recording remember where they came from, since decoding sees only the bytes.
    const urlOfBytes = new WeakMap();
    const readBytes = Response.prototype.arrayBuffer;
    Response.prototype.arrayBuffer = async function arrayBuffer() {
        const bytes = await readBytes.call(this);
        urlOfBytes.set(bytes, new URL(this.url).pathname);
        return bytes;
    };

    class Param {
        value = 0;
        peak = undefined;
        scheduled = false;

        setValueAtTime(value) {
            this.value = value;
            this.scheduled = true;
        }

        setTargetAtTime(value) {
            window.seaLevels.push(value);
        }

        exponentialRampToValueAtTime(value) {
            this.peak ??= value;
        }
    }

    class Node {
        gain = new Param();
        frequency = new Param();
        Q = new Param();
        threshold = new Param();
        ratio = new Param();
        knee = new Param();
        attack = new Param();
        release = new Param();
        next = undefined;

        connect(next) {
            this.next = next;
            return next;
        }

        // The voice's level is the first rise of the gain node it flows through.
        level() {
            for (let node = this.next; node; node = node.next) if (node.gain.peak !== undefined) return node.gain.peak;
            return undefined;
        }

        stop() {}
    }

    class Oscillator extends Node {
        // A voice sets its pitch at its start; the sea's slow swell sets it once and is no voice.
        start(at) {
            if (this.frequency.scheduled) voicesStarted.push({ kind: "tone", start: at, gain: this.level() });
        }
    }

    class BufferSource extends Node {
        buffer = undefined;
        loop = false;

        // The one-sample buffer that wakes iOS is no voice, and a looped source is the sea.
        start(at = 0) {
            if (this.loop) window.seaStarts += 1;
            else if (this.buffer.url !== undefined) recordingsStarted.push({ url: this.buffer.url, start: at });
            else if (this.buffer.length > 1) voicesStarted.push({ kind: "noise", start: at, gain: this.level() });
            else window.unlocks += 1;
        }
    }

    class RecordingAudioContext {
        state = "suspended";
        currentTime = 0;
        sampleRate = 8000;
        destination = new Node();

        resume() {
            this.state = "running";
            return Promise.resolve();
        }

        createGain() {
            return new Node();
        }

        createDynamicsCompressor() {
            return new Node();
        }

        createWaveShaper() {
            return new Node();
        }

        createBiquadFilter() {
            return new Node();
        }

        createOscillator() {
            return new Oscillator();
        }

        createBufferSource() {
            return new BufferSource();
        }

        decodeAudioData(bytes) {
            window.recordingsDecoded += 1;
            // A decoded recording lasts about as long as a spoken number does, which is longer than the table waits
            // between two words it tells in a row.
            return Promise.resolve({ length: 2, duration: 1, url: urlOfBytes.get(bytes) });
        }

        createBuffer(_channels, length) {
            const samples = new Float32Array(length);
            return { length, getChannelData: () => samples };
        }
    }

    window.AudioContext = RecordingAudioContext;
})();
