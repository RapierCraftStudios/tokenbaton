// baton voice: mic frames → 16 kHz mono Float32 chunks (50 ms each) plus a level, posted to the page.
// Audio stays in memory: nothing here records, encodes or stores anything.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;          // 1 when the AudioContext already runs at 16 kHz
    this.buf = new Float32Array(800); this.n = 0; this.pos = 0;
    this.port.onmessage = () => { this.n = 0; this.pos = 0; };   // "reset": a new clip on the kept graph starts clean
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
        this.port.postMessage({pcm: this.buf, rms: Math.sqrt(s / this.buf.length)}, [this.buf.buffer]);
        this.buf = new Float32Array(800); this.n = 0;
      }
    }
    return true;
  }
}
registerProcessor("baton-capture", Capture);
