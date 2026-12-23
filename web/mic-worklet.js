// La salida queda en silencio. Sólo enviamos al detector tramas locales de 20 ms.
class JarvisMic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = new Int16Array(640);
    this.cursor = this.clock = this.mic = this.ref = this.count = 0;
  }

  process(inputs) {
    const input = inputs[0][0];
    const reference = inputs[1][0];
    if (!input) return true;
    for (let n = 0; n < input.length; n++) {
      this.mic += input[n];
      this.ref += reference ? reference[n] : 0;
      this.count++;
      this.clock += 16000;
      if (this.clock < sampleRate) continue;
      this.clock -= sampleRate;
      const gain = 32767 / this.count;
      this.samples[this.cursor] = Math.max(-32768, Math.min(32767, this.mic * gain));
      this.samples[320 + this.cursor] = Math.max(-32768, Math.min(32767, this.ref * gain));
      this.mic = this.ref = this.count = 0;
      if (++this.cursor === 320) {
        this.port.postMessage(this.samples, [this.samples.buffer]);
        this.samples = new Int16Array(640);
        this.cursor = 0;
      }
    }
    return true;
  }
}
registerProcessor('jarvis-mic', JarvisMic);
