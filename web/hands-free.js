'use strict';

// WebRTC VAD, local y sin CDN. Una instancia y una ventana de audio por sesión.
class VoiceDetector {
  constructor(wasm) {
    this.vad = wasm;
    this.handle = wasm.fvad_new();
    this.address = wasm.malloc(640);
    if (!this.handle || !this.address || wasm.fvad_set_sample_rate(this.handle, 16000)
        || wasm.fvad_set_mode(this.handle, 2)) throw new Error('VAD');
    this.input = new Int16Array(wasm.memory.buffer, this.address, 320);
    this.reference = new Float32Array(80 * 20);
    this.noise = 0.0015;
    this.reset();
  }

  reset() {
    this.frames = [];
    this.hits = [];
    this.active = false;
    this.silence = 0;
  }

  // Además de la cancelación del dispositivo, rechazar copias de la voz que
  // acaba de reproducir la pestaña. Comparar 20 ms a 4 kHz con los últimos 400 ms.
  echo(frame) {
    const ref = this.reference;
    ref.copyWithin(0, 80);
    for (let i = 0; i < 80; ++i) ref[ref.length-80+i] = frame[320+4*i];
    let power = 0;
    for (let i = 0; i < 320; i += 4) power += frame[i] ** 2;
    if (!power) return false;
    let energy = 0, best = 0.50, match = -1;
    for (let i = 0; i < 80; ++i) energy += ref[i] ** 2;
    for (let i = 0; i <= ref.length-80; ++i) {
      if (i) energy += ref[i+79] ** 2 - ref[i-1] ** 2;
      if (!energy) continue;
      let dot = 0;
      for (let j = 0; j < 80; ++j) dot += frame[j*4] * ref[i+j];
      const similarity = (dot * dot) / (power * energy);
      if (similarity > best) {
        best = similarity;
        match = i;
      }
    }
    // Dos vocales pueden parecerse en una sola trama. El eco conserva su retardo.
    const stable = match >= 0 && this.lastMatch >= 0 && Math.abs(match - this.lastMatch) <= 16;
    this.lastMatch = match;
    return stable || best > 0.88;
  }

  process(frame, playing) {
    const echo = this.echo(frame);
    const samples = frame.subarray(0, 320);
    this.input.set(samples);
    const voice = this.vad.fvad_process(this.handle, this.address, 320);
    if (voice < 0) throw new Error('VAD');
    let power = 0;
    for (const x of samples) power += x*x;
    const rms = Math.sqrt(power/320)/32768;
    if (!voice && !this.active && !playing) {
      this.noise = this.noise * 0.97 + 0.03 * Math.min(0.012,rms);
    }
    const level = Math.min(1, rms*12);
    const threshold = playing ? 0.009 : this.active ? 0.0025 : 0.0045;
    const heard = voice && !echo && rms > Math.max(threshold, this.noise*2.3);
    // No incorporar la copia del altavoz al comienzo de una interrupción.
    this.frames.push(echo ? new Int16Array(320) : samples);
    if (!this.active) {
      // Guardar el comienzo de la primera sílaba mientras se confirma la voz.
      if (this.frames.length > 22) this.frames.shift();
      this.hits.push(heard ? 1 : 0);
      if (this.hits.length > 12) this.hits.shift();
      if (this.hits.reduce((a,b) => a+b,0) >= (playing ? 7 : 6)) {
        this.active = true;
        return {start:true, level};
      }
    } else {
      this.silence = heard ? 0 : this.silence + 1;
      if (this.silence >= 39 || this.frames.length >= 3000) return {end:true, level};
    }
    return {level};
  }

  take() {
    const frames = this.frames.slice(0, this.frames.length - Math.max(0,this.silence-8));
    this.reset();
    const bytes = frames.length*640;
    const header = new DataView(new ArrayBuffer(44));
    for (const [offset, text] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']]) {
      for (let i=0; i<text.length; ++i) header.setUint8(offset+i,text.charCodeAt(i));
    }
    for (const [offset, number] of [[4,36+bytes],[16,16],[24,16000],[28,32000],[40,bytes]]) {
      header.setUint32(offset, number, true);
    }
    for (const [offset, number] of [[20,1],[22,1],[32,2],[34,16]]) header.setUint16(offset,number,true);
    return new Blob([header,...frames], {type:'audio/wav'});
  }

  dispose() {
    this.reset();
    this.vad.free(this.address);
    this.vad.fvad_free(this.handle);
  }
}

// Audio PCM de OpenAI a 24 kHz. Programar cada bloque tan pronto como llega.
class VoicePlayer {
  constructor(context, output) {
    this.context = context;
    this.output = output;
    this.sources = new Set();
    this.nextTime = 0;
  }

  enqueue(bytes) {
    const samples = new Int16Array(bytes.buffer, bytes.byteOffset, bytes.byteLength/2);
    const buffer = this.context.createBuffer(1, samples.length, 24000);
    const out = buffer.getChannelData(0);
    for (let n = 0; n < samples.length; n++) out[n] = samples[n] / 32768;
    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.output);
    this.sources.add(source);
    source.onended = () => {
      source.disconnect();
      this.sources.delete(source);
      if (!this.sources.size) this.done?.();
    };
    if (this.nextTime <= this.context.currentTime) this.nextTime = this.context.currentTime + 0.085;
    source.start(this.nextTime);
    this.nextTime += buffer.duration;
  }

  async read(stream, signal, onStart) {
    let carry = new Uint8Array(0), started = false;
    const reader = stream.getReader();
    try {
      while (!signal.aborted) {
        const {value,done} = await reader.read();
        if (done || signal.aborted) break;
        const joined = new Uint8Array(carry.length + value.length);
        joined.set(carry);
        joined.set(value, carry.length);
        // Las fronteras de red no siempre coinciden con las de las muestras.
        const size = joined.length - joined.length%2;
        if (size < 2048) {
          carry = joined;
          continue;
        }
        if (!started) onStart();
        started = true;
        this.enqueue(joined.subarray(0,size));
        carry = joined.slice(size);
      }
      if (signal.aborted) return;
      if (carry.length%2 || (!started && !carry.length)) throw new Error('Audio incompleto');
      if (carry.length) {
        if (!started) onStart();
        this.enqueue(carry);
      }
    } finally {
      reader.releaseLock();
    }
  }

  finish() {
    if (this.sources.size) return new Promise(resolve => { this.done = resolve; });
  }

  stop() {
    for (const source of this.sources) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
    this.sources.clear();
    this.done?.();
  }
}

class HandsFree {
  constructor({state, turn, stop, voice}) {
    this.onState = state;
    this.onTurn = turn;
    this.onStop = stop;
    this.fetchVoice = voice;
    this.lifetime = new AbortController();
    this.closed = false;
    this.echoUntil = 0;
    this.misses = 0;
  }

  change(phase) {
    if (this.closed) return;
    this.phase = phase;
    clearTimeout(this.timer);
    if (phase === 'waiting') {
      this.timer = setTimeout(() => this.close('Manos libres se apagó por inactividad.'), 90000);
    } else if (phase !== 'speaking') {
      this.timer = setTimeout(() => this.close('Se agotó el tiempo de espera. Micrófono apagado.'), 90000);
    }
    this.onState(phase);
  }

  async start() {
    this.change('requesting');
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio || !window.AudioWorkletNode || !navigator.mediaDevices?.getUserMedia || !window.WebAssembly) {
      return this.close('Manos libres requiere un navegador compatible. Puedes usar el micrófono manual.');
    }
    try {
      this.context = new Audio({latencyHint:'interactive'});
      const context = this.context;
      // Pedir permiso y reanudar el audio en el mismo gesto, también en Safari.
      const mic = navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:true, noiseSuppression:true, autoGainControl:true, channelCount:1
      }}).then(stream => {
        if (this.closed) stream.getTracks().forEach(track => track.stop());
        else this.stream = stream;
      });
      const detector = fetch('/web/vendor/fvad/libfvad.wasm',{signal:this.lifetime.signal})
        .then(response => response.arrayBuffer()).then(bytes => WebAssembly.instantiate(bytes));
      const [module] = await Promise.all([detector, mic, context.resume(),
        context.audioWorklet.addModule('/web/mic-worklet.js')]);
      if (this.closed) return;
      this.detector = new VoiceDetector(module.instance.exports);
      const node = this.node = new AudioWorkletNode(context,'jarvis-mic',{
        numberOfInputs:2, numberOfOutputs:1, outputChannelCount:[1],
        channelCount:1, channelCountMode:'explicit'
      });
      const source = context.createMediaStreamSource(this.stream);
      source.connect(node,0,0);
      this.output = context.createGain();
      const meter = context.createAnalyser();
      meter.fftSize = 1024;
      const waveform = new Float32Array(meter.fftSize);
      this.output.connect(meter);
      meter.connect(context.destination);
      this.output.connect(node,0,1);
      node.connect(context.destination);
      const lost = () => this.close('Se interrumpió el micrófono. Activa manos libres para continuar.');
      const track = this.stream.getAudioTracks()[0];
      if (!track || track.readyState === 'ended') return lost();
      track.onended = track.onmute = lost;
      node.onprocessorerror = lost;
      context.onstatechange = () => { if (context.state !== 'running') lost(); };
      node.port.onmessage = ({data}) => {
        if (this.closed || this.phase === 'thinking') return;
        try {
          const frame = this.detector.process(data, this.phase === 'speaking' || performance.now() < this.echoUntil);
          if (this.phase === 'speaking') {
            meter.getFloatTimeDomainData(waveform);
            let power = 0;
            for (const sample of waveform) power += sample*sample;
            window.jarvisLevel = Math.min(1,Math.sqrt(power/waveform.length)*9);
          } else window.jarvisLevel = frame.level;
          if (frame.start) {
            this.cancelTurn();
            this.change('listening');
          }
          if (frame.end) this.send();
        } catch { lost(); }
      };
      this.change('waiting');
    } catch (err) {
      this.close(err.name === 'NotAllowedError' ? 'Permite el acceso al micrófono para hablar con Jarvis.'
        : 'No pude activar manos libres. Prueba el micrófono manual.');
    }
  }

  async send() {
    if (this.closed || this.phase !== 'listening') return;
    const form = new FormData();
    form.append('audio',this.detector.take(),'voz.wav');
    form.append('continuo','true');
    const request = this.request = new AbortController();
    this.change('thinking');
    try {
      await this.onTurn(form, this, request.signal);
    } finally {
      if (!this.closed && !request.signal.aborted) {
        this.request = null;
        // Mantener las primeras sílabas si el usuario empezó justo al acabar la voz.
        this.change('waiting');
      }
    }
  }

  async speak(parts, signal) {
    const player = this.player = new VoicePlayer(this.context,this.output);
    this.change('loading');
    for (const part of parts) {
      if (signal.aborted) return false;
      const stream = await this.fetchVoice(part, signal);
      if (signal.aborted) return false;
      await player.read(stream,signal,() => this.change('speaking'));
      if (signal.aborted) return false;
    }
    await player.finish();
    if (signal.aborted) return false;
    this.echoUntil = performance.now() + 240;
    this.player = null;
    return true;
  }

  cancelTurn() {
    this.request?.abort();
    this.request = null;
    this.player?.stop();
    this.player = null;
  }

  interrupt() {
    if (!['loading','speaking'].includes(this.phase)) return;
    this.cancelTurn();
    this.detector.reset();
    this.echoUntil = performance.now() + 240;
    this.change('waiting');
  }

  close(reason='') {
    if (this.closed) return;
    this.closed = true;
    clearTimeout(this.timer);
    this.lifetime.abort();
    this.cancelTurn();
    this.stream?.getTracks().forEach(track => track.stop());
    if (this.node) {
      this.node.port.onmessage = null;
      this.node.port.close();
      this.node.disconnect();
    }
    this.detector?.dispose();
    if (this.context) {
      this.context.onstatechange = null;
      this.context.close().catch(() => {});
    }
    window.jarvisLevel = 0;
    this.onStop(reason);
  }
}
