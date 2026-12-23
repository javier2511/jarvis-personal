// Ejecutar desde la raíz con node --test tests/voice.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const lib = new WebAssembly.Module(fs.readFileSync('web/vendor/fvad/libfvad.wasm'));
const code = fs.readFileSync('web/hands-free.js','utf8');
const {VoiceDetector, VoicePlayer, HandsFree} = vm.runInNewContext(
  code + '\n;({VoiceDetector, VoicePlayer, HandsFree})',
  {Blob, DataView, Int16Array, Uint8Array, AbortController, window:{}, clearTimeout, setTimeout}
);
function detector() {
  return new VoiceDetector(new WebAssembly.Instance(lib).exports);
}

// Señal periódica con tres armónicos y modulación, sin grabaciones personales.
function frame(n) {
  const samples = new Int16Array(640);
  for (let j=0; j<320; ++j) {
    const time = (320*n+j)/16000;
    const t = 2*Math.PI*(178*time+0.4*Math.sin(22*time));
    samples[j] = (0.85+0.15*Math.cos(29*time)) * (7200*Math.sin(t)+3100*Math.sin(t*2)+1700*Math.sin(t*5));
  }
  return samples;
}

test('el silencio no crea turnos y el audio se limita al margen inicial', async () => {
  const vad = detector();
  const empty = new Int16Array(640);
  for (let i=0; i<500; ++i) assert.ok(!vad.process(empty,false).start);
  assert.equal(vad.frames.length,22);
  const wav = await vad.take().arrayBuffer();
  const view = new DataView(wav);
  assert.equal(view.getUint32(24,true),16000);
  assert.equal(view.getUint32(40,true),22*640);
  assert.equal(wav.byteLength,44+22*640);
  vad.dispose();
});

test('el eco retrasado y atenuado de la respuesta no genera otra orden', () => {
  const vad = detector();
  for (let i=0; i<60; ++i) {
    const data = new Int16Array(640);
    data.set(frame(i).subarray(0,320),320);
    if (i>=5) data.set(frame(i-5).subarray(0,320).map(x=>x*0.4));
    assert.ok(!vad.process(data,true).start);
  }
  vad.dispose();
});

test('el detector une pausas cortas y termina al volver el silencio', () => {
  const vad = detector();
  const empty = new Int16Array(640);
  let starts = 0, ends = 0;
  for (let i=0; i<110; ++i) {
    const data = i < 25 || (i>=37 && i<60) ? frame(i) : empty;
    const event = vad.process(data,false);
    if (event.start) starts++;
    if (event.end) {
      ends++;
      assert.ok(i>=98);
      vad.take();
    }
  }
  assert.equal(starts,1);
  assert.equal(ends,1);
  vad.dispose();
});

test('los límites de paquetes impares conservan todas las muestras PCM', async () => {
  const player = new VoicePlayer({},{});
  const chunks = [];
  player.enqueue = bytes => chunks.push(Buffer.from(bytes));
  const stream = new ReadableStream({
    start(s) {
      s.enqueue(new Uint8Array(4095).fill(1));
      s.enqueue(new Uint8Array(4097).fill(2));
      s.close();
    }
  });
  let starts = 0;
  await player.read(stream,new AbortController().signal,()=>starts++);
  assert.equal(starts,1);
  assert.deepEqual(Buffer.concat(chunks), Buffer.concat([Buffer.alloc(4095,1),Buffer.alloc(4097,2)]));
});

test('cerrar aborta la respuesta pendiente y libera micrófono y reproductor una sola vez', () => {
  const events = [];
  const live = new HandsFree({stop:()=>events.push('salir')});
  live.stream = {getTracks:()=>[{stop:()=>events.push('mic')} ]};
  live.player = {stop:()=>events.push('voz')};
  const request = live.request = new AbortController();
  live.close();
  live.close();
  assert.ok(request.signal.aborted);
  assert.deepEqual(events,['voz','mic','salir']);
});

test('una segunda voz puede interrumpir una respuesta a distintos volúmenes', () => {
  for (const volume of [1,0.6,0.25]) {
    const vad = detector();
    let detected = false;
    for (let n=0; n<30; ++n) {
      const data = frame(n);
      for (let i=0; i<320; ++i) {
        data[i] *= volume;
        const t = 2*Math.PI*(n*320+i)/16000;
        data[320+i] = 8500*Math.sin(t*235)+1600*Math.sin(t*470);
      }
      if (vad.process(data,true).start) detected = true;
    }
    assert.ok(detected);
    vad.dispose();
  }
});
