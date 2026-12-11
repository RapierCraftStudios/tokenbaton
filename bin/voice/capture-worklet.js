// baton voice: mic frames → 16 kHz mono Float32 chunks (20 ms each: the speech server hears a word sooner) plus a level. Live dictation: the audio goes straight
// to the speech worker over its own MessageChannel ("attach"), and the page only gets the level, so a busy page (a render,
// a poll) can't hold the audio up; otherwise (Whisper, the mic test) the page gets the chunks and passes them on.
// Audio stays in memory: nothing here records, encodes or stores anything.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;          // 1 when the AudioContext already runs at 16 kHz
    this.buf = new Float32Array(320); this.n = 0; this.pos = 0;
    this.out = null;                          // the worker's port while a live clip is attached
    this.port.onmessage = ({data}) => {
      if (data && data.t === "attach") { this.detach(); this.out = data.port; this.n = 0; this.pos = 0; return; }
      if (data === "detach") { this.detach(); return; }
      this.n = 0; this.pos = 0;               // "reset": a new clip on the kept graph starts clean
    };
  }
  // the clip ends: what is left in the buffer, then "eos" on the same port, so the worker knows it has every sample
  detach() {
    if (!this.out) return;
    if (this.n) { const b = this.buf.slice(0, this.n); this.out.postMessage({pcm: b}, [b.buffer]); }
    this.out.postMessage({t: "eos"});
    this.out.close(); this.out = null; this.n = 0;
  }
  process(inputs) {
    const ch = inputs[0];
    if (!ch || !ch.length) return true;
    const L = ch[0], R = ch[1];
    for (let i = 0; i < L.length; i++) {
      this.pos += 1;
      if (this.pos < this.ratio) continue;     // simple decimation when the device won't run at 16 kHz
      this.pos -= this.ratio;
      this.buf[this.n++] = R ? (L[i] + R[i]) / 2 : L[i];
      if (this.n === this.buf.length) {
        let s = 0; for (const v of this.buf) s += v * v;
        const rms = Math.sqrt(s / this.buf.length);
        if (this.out) { this.out.postMessage({pcm: this.buf}, [this.buf.buffer]); this.port.postMessage({rms, n: 320}); }
        else this.port.postMessage({pcm: this.buf, rms}, [this.buf.buffer]);
        this.buf = new Float32Array(320); this.n = 0;
      }
    }
    return true;
  }
}
registerProcessor("baton-capture", Capture);
