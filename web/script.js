'use strict';
const $ = id => document.getElementById(id);
const body = document.body;
const audio = $('audio');
const messages = $('messages');
let name = '';
let muted = localStorage.getItem('jarvis-silencio') === '1';
let recorder, timer, cancelSpeech, idleTimer, manualRequest;
let live = null;
let state = 'idle';
let currentList = 'sin-lista';

function setState(next) {
  if (next !== 'idle') Access.stop();
  state = body.dataset.state = next;
  const labels = {
    idle: 'Toca para hablar', listening: 'Escuchando · Toca para terminar',
    thinking: 'Pensando…', requesting: 'Activando micrófono…',
    speaking: 'Toca para interrumpir', loading: 'Preparando voz…'
  };
  const liveLabels = {
    waiting:'Te escucho', listening:'Escuchando…', speaking:'Habla para interrumpir',
    requesting:'Activando…', thinking:'Pensando…', loading:'Preparando voz…'
  };
  const label = (live ? liveLabels[next] : labels[next]) || labels.idle;
  $('status').textContent = label;
  const ready = next === 'idle' || next === 'waiting';
  const toggle = $('continuous');
  toggle.disabled = (!live && !ready) || !name;
  toggle.setAttribute('aria-pressed',String(Boolean(live)));
  toggle.querySelector('span').textContent = live ? 'Finalizar' : 'Manos libres';
  toggle.title = live ? 'Apagar el micrófono y terminar' : 'Conversación continua con micrófono abierto';
  $('liveTip').hidden = !live;
  body.classList.toggle('hands-free',Boolean(live));
  for (const id of ['reactor','voice','record']) {
    const enabled = live ? ['listening','speaking','loading'] : ['idle','listening','speaking'];
    $(id).disabled = !enabled.includes(next) || !name;
    $(id).setAttribute('aria-label',live && next === 'listening' ? 'Enviar ahora' : label);
  }
  document.querySelectorAll('#shortcuts button, #command .send, #memory, #alerts, #focus, #openBook, #openExpenses, .day-action, .task-link, #restart, #home, #resume, #refresh, .mail-actions button, .player-actions button')
    .forEach(button => button.disabled = !ready);
  $('logout').disabled = !live && !ready;
}

function clock() {
  const now = new Date();
  const hour = now.getHours();
  const greeting = hour < 6 || hour >= 19 ? 'Buenas noches' : hour < 12 ? 'Buenos días' : 'Buenas tardes';
  const date = now.toLocaleDateString('es-MX', {weekday:'long',day:'numeric',month:'long'});
  const time = now.toLocaleTimeString('es-MX', {hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  $('date').textContent = date + '  ·  ' + time;
  const accent = document.createElement('em');
  accent.textContent = name || 'Jarvis';
  $('greeting').replaceChildren(name ? greeting + ', ' : 'Acceso a ', accent);
}

function resetView() {
  currentList = 'sin-lista';
  messages.replaceChildren();
  $('resume').hidden = true;
  body.classList.remove('chat');
  $('text').value = '';
  $('notice').textContent = '';
}

function lock() {
  clearTimeout(idleTimer);
  stopMicrophones();
  cancelSpeech?.();
  name = '';
  Access.clear();
  clearPhones();
  Studio.clear();
  Day.clear();
  Expenses.clear();
  Notebook.clear();
  Alerts.clear();
  Panels.clear();
  $('drawer').close();
  $('preference').checked = false;
  $('facts').replaceChildren();
  $('fact').value = '';
  $('feedback').textContent = '';
  resetView();
  body.classList.add('locked');
  setState('idle');
  clock();
  Access.status();
}

async function api(url, method='GET', data, signal) {
  const options = {method, cache:'no-store',signal};
  if (data instanceof FormData) options.body = data;
  else if (data) {
    options.headers = {'Content-Type':'application/json'};
    options.body = JSON.stringify(data);
  }
  let response;
  try {
    response = await fetch(url,options);
  } catch {
    throw new Error('No pude conectar con Jarvis. Revisa tu conexión.');
  }
  if (signal?.aborted) throw new Error('Operación cancelada.');
  if (response.status === 401) {
    lock();
    throw new Error(url === '/acceso' ? 'Clave incorrecta.' : 'Inicia sesión para continuar.');
  }
  if (!response.ok && (url.startsWith('/spotify/') || url.startsWith('/notas') || url.startsWith('/gastos') || url === '/memoria' || url.startsWith('/voz/') || url.startsWith('/car/') || url.startsWith('/avisos') || url.startsWith('/pendientes') || url.startsWith('/contexto'))) {
    const error = await response.json();
    if (typeof error.detail === 'string') throw new Error(error.detail);
  }
  if (!response.ok) throw new Error('No se pudo completar la solicitud. Inténtalo de nuevo.');
  if (!['/avisos','/contexto'].includes(url)) {
    clearTimeout(idleTimer);
    if (url !== '/salir') idleTimer = setTimeout(lock,30*60*1000);
  }
  if (url === '/voz/continua') return response.body;
  return ['/voz','/voz/muestra'].includes(url) ? response.blob() : response.json();
}

function message(text, user=false) {
  body.classList.add('chat');
  $('resume').hidden = true;
  const article = document.createElement('article');
  if (user) article.className = 'user';
  else {
    const author = document.createElement('b');
    author.textContent = 'Jarvis';
    article.append(author);
  }
  article.append(document.createTextNode(text));
  messages.append(article);
  messages.scrollTop = messages.scrollHeight;
  return article;
}

async function openSession() {
  const profile = await api('/sesion');
  name = profile.nombre;
  resetView();
  body.classList.remove('locked');
  clock();
  for (const turn of profile.turnos) {
    message(turn.usuario,true);
    message(turn.jarvis);
  }
  setState('idle');
  Panels.update();
  Alerts.start();
  Studio.start();
  openPhoneSettings();
  Expenses.start();
  Notebook.start();
}

$('home').onclick = () => {
  body.classList.remove('chat');
  $('resume').hidden = !messages.childElementCount;
  Panels.update();
};
$('resume').onclick = () => {
  body.classList.add('chat');
  $('resume').hidden = true;
  messages.scrollTop = messages.scrollHeight;
};

$('logout').onclick = async () => {
  stopMicrophones();
  try {
    setState('thinking');
    await api('/salir','POST');
    lock();
  } catch(e) { setState('idle'); $('notice').textContent = e.message; }
};

$('restart').onclick = async () => {
  stopMicrophones();
  setState('thinking');
  try {
    await api('/conversacion','DELETE');
    resetView();
    Panels.update(true);
    $('text').focus();
  } catch(e) { $('notice').textContent = e.message; }
  finally { setState('idle'); }
};

function volumeIcon() {
  const label = muted ? 'Activar voz' : 'Silenciar voz';
  $('volume').title = label;
  $('volume').setAttribute('aria-label',label);
  $('volume').querySelector('use').setAttribute('href',muted ? '#muted' : '#speaker');
}
$('volume').onclick = () => {
  muted = !muted;
  localStorage.setItem('jarvis-silencio',muted?'1':'0');
  volumeIcon();
  if (muted) {
    Access.stop();
    cancelSpeech?.();
    live?.interrupt();
  }
};

function* voiceParts(text) {
  // El sintetizador limita cada petición. Mantener el orden y parar al interrumpir.
  text = text.trim();
  while (text && !muted) {
    let end = Math.min(text.length, 2400);
    if (end < text.length) {
      const part = text.slice(0, end);
      const boundary = Math.max(part.lastIndexOf('. '), part.lastIndexOf('\n'));
      const space = part.lastIndexOf(' ');
      end = boundary > 1000 ? boundary + 1 : space > 1000 ? space : end;
    }
    yield text.slice(0,end);
    text = text.slice(end).trim();
  }
}

async function speak(text, conversation, signal) {
  if (conversation) return conversation.speak(voiceParts(text), signal);
  for (const part of voiceParts(text)) {
    setState('loading');
    const blob = await api('/voz','POST',{texto:part});
    text = text.trim().slice(part.length).trim();
    if (muted || !await playVoice(blob, text)) return false;
  }
  return !muted;
}

async function playVoice(blob, rest='') {
  const url = URL.createObjectURL(blob);
  try {
    setState('speaking');
    return await new Promise((resolve,reject) => {
      cancelSpeech = () => resolve(false);
      audio.onended = () => resolve(true);
      audio.onerror = reject;
      audio.src = url;
      audio.play().catch(reject);
    });
  } catch (error) {
    if (error?.name !== 'NotAllowedError') throw error;
    // Safari puede requerir un toque para reproducir el primer audio.
    const play = document.createElement('button');
    play.className = 'play';
    play.textContent = 'Escuchar respuesta';
    play.onclick = async () => {
      if (state !== 'idle') return;
      play.remove();
      try { if (await playVoice(blob, rest) && rest) await speak(rest); }
      catch { $('notice').textContent = 'No pude reproducir el audio.'; }
      finally { setState('idle'); }
    };
    messages.append(play);
    return false;
  } finally {
    cancelSpeech = audio.onended = audio.onerror = null;
    audio.pause();
    audio.removeAttribute('src');
    URL.revokeObjectURL(url);
  }
}

function showEmails({encabezado, mensajes, lista_id}) {
  currentList = lista_id || 'sin-lista';
  messages.querySelectorAll('.mail-actions').forEach(row => row.remove());
  const reply = message(encabezado);
  reply.classList.add('mail-list');
  for (const [index, mail] of mensajes.entries()) {
    const item = document.createElement('section');
    const priority = document.createElement('span');
    priority.className = 'mail-priority';
    priority.dataset.priority = mail.prioridad;
    priority.textContent = String(index+1).padStart(2,'0') + '  ·  ' + (mail.prioridad || 'importante');
    const subject = document.createElement('strong');
    subject.textContent = mail.asunto;
    const sender = document.createElement('small');
    sender.textContent = mail.remitente;
    const preview = document.createElement('p');
    preview.textContent = mail.resumen;
    item.append(priority, subject, sender, preview);
    if (mail.detalle && mail.detalle !== mail.resumen) {
      const details = document.createElement('details');
      const toggle = document.createElement('summary');
      toggle.textContent = 'Ver mensaje';
      const bodyText = document.createElement('p');
      bodyText.textContent = mail.detalle;
      details.append(toggle, bodyText);
      details.ontoggle = () => {
        toggle.textContent = details.open ? 'Ocultar mensaje' : 'Ver mensaje';
        preview.hidden = details.open;
      };
      item.append(details);
    }
    if (lista_id && mail.detalle) {
      const actions = document.createElement('div');
      actions.className = 'mail-actions';
      for (const [label, command] of [['Leer completo','Léeme el correo '],['Preparar respuesta','Prepara una respuesta para el correo ']]) {
        const button = document.createElement('button');
        button.textContent = label;
        button.disabled = state !== 'idle';
        button.onclick = () => {
          if (['idle','waiting'].includes(state) && currentList === lista_id) {
            live?.close();
            run(command + (index+1));
          }
        };
        actions.append(button);
      }
      item.append(actions);
    }
    reply.append(item);
  }
  reply.scrollIntoView({block:'start'});
  return reply;
}

async function run(text, recording, conversation, signal) {
  $('notice').textContent = '';
  setState('thinking');
  if (text) message(text,true);
  let keepPosition = false;
  try {
    if (recording) recording.set('lista_id', currentList);
    const data = recording ? await api('/audio','POST',recording,signal) : await api('/comando','POST',{texto:text,lista_id:currentList});
    if (signal?.aborted) return;
    if (conversation) {
      if (data.control_voz === 'terminar') return conversation.close('Conversación terminada. Micrófono apagado.');
      if (data.control_voz === 'reintentar') {
        if (++conversation.misses >= 3) return conversation.close('No distinguí la voz. Micrófono apagado.');
        $('notice').textContent = 'No te entendí. Te sigo escuchando.';
        return;
      }
      conversation.misses = 0;
    }
    if (!text) message(data.usuario,true);
    const emailList = Boolean(data.correos?.mensajes?.length);
    keepPosition = emailList;
    const reply = emailList ? showEmails(data.correos) : message(data.resultado);
    if (data.libreta) {
      conversation?.close();
      Notebook.open(data.libreta, data.resultado);
      if (data.libreta==='tareas') Day.update();
      return;
    }
    if (data.gastos) {
      conversation?.close();
      Expenses.open(data.gastos);
      return;
    }
    if (data.panel?.tipo === 'contexto') { Day.answer(data,reply); keepPosition = true; }
    else if (data.actualizar === 'avisos') Alerts.link(reply);
    else if (Panels.answer(data, reply)) keepPosition = true;
    if (data.borrador || data.lectura) {
      reply.scrollIntoView({block:'start'});
      keepPosition = true;
    }
    if (data.borrador) {
      const copy = document.createElement('button');
      copy.className = 'play';
      copy.textContent = 'Copiar borrador';
      copy.onclick = async () => {
        try {
          await navigator.clipboard.writeText(data.borrador);
          copy.textContent = 'Copiado';
        } catch { copy.textContent = 'Selecciona el texto para copiar'; }
      };
      const status = document.createElement('small');
      status.className = 'draft-status';
      status.textContent = 'Solo en pantalla · Sin enviar';
      reply.append(status, copy);
    }
    const spoken = data.texto_voz ?? data.resultado;
    for (const action of data.acciones || []) {
      if (action.tipo !== 'abrir_url') continue;
      const url = new URL(action.url);
      if (url.origin === 'https://www.google.com' && url.pathname.startsWith('/maps/')) {
        const link = document.createElement('a');
        link.href = url.href;
        link.textContent = 'Abrir en Google Maps ↗';
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        reply.append(document.createElement('br'),link);
      }
    }
    if (data.accion_id) {
      const button = document.createElement('button');
      button.textContent = 'Reanudar Spotify';
      button.className = 'play';
      button.onclick = async () => {
        if (button.disabled) return;
        live?.close('Micrófono apagado para reproducir música.');
        button.disabled = true;
        try {
          const result = await api('/accion-despues','POST',{accion_id:data.accion_id});
          Panels.invalidate('musica');
          button.textContent = result.resultado?.[0] || 'No pude iniciar Spotify.';
        } catch { button.textContent = 'Acción no disponible. Pide música de nuevo.'; }
      };
      button.hidden = !muted;
      reply.append(button);
      // El modo silencioso y las interrupciones no deben iniciar música.
      try {
        if (!muted && spoken && await speak(spoken,conversation,signal) && !signal?.aborted) {
          await button.onclick();
        }
      } finally {
        button.hidden = false;
      }
    } else if (!muted && spoken) {
      await speak(spoken,conversation,signal);
    }
  } catch(e) {
    if (signal?.aborted) return;
    if (conversation) {
      const detail = ['loading','speaking'].includes(state)
        ? 'No pude reproducir la voz. La respuesta está en pantalla.' : e.message;
      return conversation.close(detail + ' Micrófono apagado.');
    }
    if (name) {
      if (['loading','speaking'].includes(state)) {
        $('notice').textContent = 'No pude reproducir la voz. La respuesta está en pantalla.';
      } else message(e.message);
    }
  } finally {
    if (!signal?.aborted && !keepPosition) messages.scrollTop = messages.scrollHeight;
    if (!conversation) setState('idle');
  }
}

$('command').onsubmit = event => {
  event.preventDefault();
  const text = $('text').value.trim();
  if (!text || !['idle','waiting'].includes(state)) return;
  live?.close();
  $('text').value = '';
  run(text);
};
const services = {
  google: 'Google para Calendar y Gmail',
  whoop: 'WHOOP',
  spotify: 'Spotify'
};
for (const button of $('shortcuts').children) {
  button.onclick = async () => {
    live?.close();
    const {service, text} = button.dataset;
    setState('thinking');
    try {
      const status = await api('/' + service + '/status');
      if (!status.conectado || button.dataset.result === 'desconectado') {
        const reply = message('Necesito tu autorización para acceder a este servicio.');
        const link = document.createElement('a');
        link.href = '/' + service + '/login';
        link.textContent = 'Conectar ' + services[service] + ' ↗';
        reply.append(document.createElement('br'),link);
        messages.scrollTop = messages.scrollHeight;
        return;
      }
      await run(text);
    } catch (e) {
      $('notice').textContent = e.message;
    } finally {
      setState('idle');
    }
  };
}

$('continuous').onclick = () => {
  if (live) return live.close('Micrófono apagado.');
  if (!name || state !== 'idle' || document.hidden) return;
  $('notice').textContent = '';
  live = new HandsFree({
    state:setState,
    turn:(form,conversation,signal) => run('',form,conversation,signal),
    voice:(texto,signal) => api('/voz/continua','POST',{texto},signal),
    stop:reason => {
      live = null;
      setState('idle');
      $('notice').textContent = reason;
    }
  });
  live.start();
};

function stopMicrophones(reason='') {
  live?.close(reason);
  if (manualRequest) {
    manualRequest = null;
    clearTimeout(timer);
    if (recorder) {
      recorder.onstop = recorder.ondataavailable = null;
      if (recorder.state !== 'inactive') recorder.stop();
      recorder.stream.getTracks().forEach(t => t.stop());
      recorder = null;
    }
    setState('idle');
    $('notice').textContent = reason;
  }
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopMicrophones('Micrófono apagado al salir de la pantalla.');
});
window.addEventListener('pagehide', () => stopMicrophones());
window.addEventListener('offline', () => stopMicrophones('Sin conexión. Micrófono apagado.'));
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') stopMicrophones('Micrófono apagado.');
});

async function microphone() {
  if (live) {
    if (state === 'listening') return live.send();
    return live.interrupt();
  }
  if (state === 'speaking') return cancelSpeech?.();
  if (state === 'listening') {
    setState('thinking');
    recorder.stop();
    return;
  }
  if (state !== 'idle' || !name) return;
  $('notice').textContent = '';
  setState('requesting');
  let stream;
  const request = manualRequest = {};
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio:true});
    if (manualRequest !== request) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    const type = ['audio/mp4','audio/webm;codecs=opus','audio/webm','audio/ogg']
      .find(t => MediaRecorder.isTypeSupported(t));
    recorder = new MediaRecorder(stream,type ? {mimeType:type} : undefined);
    const chunks = [];
    recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    recorder.onstop = () => {
      if (manualRequest !== request) return;
      manualRequest = null;
      clearTimeout(timer);
      stream.getTracks().forEach(track => track.stop());
      if (!chunks.length) {
        recorder = null;
        $('notice').textContent = 'No escuché audio. Vuelve a intentarlo.';
        return setState('idle');
      }
      const form = new FormData();
      const mime = recorder.mimeType || chunks[0].type;
      recorder = null;
      const ext = mime.includes('mp4') ? 'm4a' : mime.includes('ogg') ? 'ogg' : 'webm';
      form.append('audio',new Blob(chunks,{type:mime}),'voz.'+ext);
      run('',form);
    };
    recorder.start();
    setState('listening');
    timer = setTimeout(() => { if (state === 'listening') microphone(); },60000);
  } catch {
    stream?.getTracks().forEach(track => track.stop());
    if (manualRequest !== request) return;
    manualRequest = recorder = null;
    $('notice').textContent = 'No pude usar el micrófono. Revisa el permiso o escribe tu mensaje.';
    setState('idle');
  }
}
for (const id of ['reactor','voice','record']) $(id).onclick = microphone;

const toneHints = {
  sobrio: 'Directo y preciso, sin bromas.',
  equilibrado: 'Cercano y tranquilo, con un toque de humor.',
  ingenioso: 'Humor sutil cuando la situación lo permite.'
};
const settings = document.querySelectorAll('#tones button, #linkedin');

async function saveSetting(contenido) {
  settings.forEach(button => button.disabled = true);
  try {
    const item = await api('/memoria','POST',{contenido,preferencia:true});
    if (item.regla?.tipo === 'correo') Panels.invalidate('correo');
    await listMemory();
    $('feedback').textContent = item.duplicado ? 'Ya lo recordaba.' : 'Preferencia guardada.';
  } catch(e) { $('feedback').textContent = e.message; }
  finally { settings.forEach(button => button.disabled = false); }
}

for (const button of $('tones').querySelectorAll('button')) {
  button.onclick = () => saveSetting('Tono ' + button.dataset.tone);
}
$('linkedin').onclick = () => saveSetting(
  $('linkedin').getAttribute('aria-checked') === 'true'
    ? 'Ignora los correos de LinkedIn' : 'Vuelve a mostrar los correos de LinkedIn'
);

function openPhoneSettings() {
  if (!name || location.hash!=='#spotify') return;
  if (!$('drawer').open) $('memory').click();
  if (!$('drawer').open) return;
  $('spotifyPhone').open = true;
  $('spotifyPhone').scrollIntoView({block:'nearest'});
  history.replaceState(null,'',location.pathname);
}
window.addEventListener('hashchange',openPhoneSettings);
let phoneRequest = 0, phoneTimer;
function phoneSearch(active) {
  clearTimeout(phoneTimer);
  $('detectPhone').hidden = active;
  $('openSpotify').hidden = !active;
  if (active && !document.hidden) phoneTimer = setTimeout(()=>listPhones(),9000);
}
async function phoneAccount() {
  try {
    const data = await api('/spotify/cuenta');
    if (name && $('spotifyPhone').open) $('phoneAccount').textContent =
      data.nombre ? 'Cuenta de Spotify · '+data.nombre : 'Comprueba que usas la misma cuenta en Spotify.';
  } catch { /* La selección funciona incluso si Spotify no ofrece el nombre. */ }
}
function clearPhones() {
  phoneRequest++;
  phoneSearch(false);
  $('phoneGuide').hidden = true;
  $('phoneAccount').textContent = '';
  $('spotifyPhone').open = false;
  $('phoneList').replaceChildren();
  $('phoneStatus').textContent = '';
}
async function listPhones(key, start=false) {
  clearTimeout(phoneTimer);
  const request = ++phoneRequest;
  const list = $('phoneList'), status = $('phoneStatus'), refresh = $('refreshPhones');
  list.replaceChildren();
  refresh.disabled = $('detectPhone').disabled = true;
  status.textContent = key ? 'Guardando…' : 'Buscando teléfonos…';
  try {
    if (start) await api('/spotify/iphone/buscar','POST');
    const data = await api('/spotify/iphone',key ? 'POST' : 'GET',key ? {clave:key} : null);
    if (request!==phoneRequest || !name) return;
    const phones = data.telefonos;
    const selected = phones.find(phone=>phone.elegido);
    $('phoneGuide').hidden = data.vinculado;
    phoneSearch(data.buscando && !data.vinculado);
    status.textContent = selected ? 'Vinculado · '+selected.nombre :
      data.buscando && !data.vinculado ? 'Buscando tu iPhone… Puedes cambiar a Spotify.' :
      !data.vinculado && data.estado==='otros' ? 'Spotify solo muestra otros dispositivos.' :
      !data.vinculado && data.estado==='vacio' ? 'Spotify todavía no muestra dispositivos.' :
      data.aviso || 'Elige tu iPhone para vincularlo.';
    for (const phone of phones) {
      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('aria-pressed',String(phone.elegido));
      const label = document.createElement('span'), action = document.createElement('small');
      label.textContent = phone.nombre+(phone.activo ? ' · Activo' : '');
      action.textContent = phone.elegido ? '✓ Vinculado' : 'Elegir';
      button.append(label,action);
      button.disabled = phone.elegido;
      button.onclick = () => {
        if (confirm('¿Usar «'+phone.nombre+'» como tu único iPhone para Spotify?')) listPhones(phone.clave);
      };
      list.append(button);
    }
    if (key) Panels.invalidate('musica');
  } catch(e) {
    if (request===phoneRequest) {
      status.textContent = e.message;
      phoneSearch(false);
    }
  } finally {
    if (request===phoneRequest) refresh.disabled = $('detectPhone').disabled = false;
  }
}
$('spotifyPhone').ontoggle = () => {
  if ($('spotifyPhone').open && name) {listPhones(); phoneAccount();}
  else clearPhones();
};
$('refreshPhones').onclick = () => listPhones();
$('detectPhone').onclick = () => listPhones(null,true);
document.addEventListener('visibilitychange',()=>{
  if (document.hidden) clearTimeout(phoneTimer);
  else if (name && $('spotifyPhone').open && !$('refreshPhones').disabled) listPhones();
});

async function listMemory() {
  const facts = await api('/memoria');
  const tone = facts.find(f => f.regla?.tipo === 'tono')?.regla.valor || 'equilibrado';
  $('toneHint').textContent = toneHints[tone];
  for (const button of $('tones').querySelectorAll('button')) {
    button.setAttribute('aria-pressed',String(button.dataset.tone === tone));
  }
  const linkedin = facts.find(f => f.regla?.objetivo === 'linkedin')?.regla.valor || 'ignorar';
  $('linkedin').setAttribute('aria-checked',String(linkedin !== 'ignorar'));
  $('linkedin').textContent = {ignorar:'Omitido', mostrar:'Incluido', priorizar:'Prioritario'}[linkedin];
  $('facts').replaceChildren();
  if (!facts.length) $('facts').textContent = 'Aún no hay recuerdos guardados.';
  for (const item of facts) {
    const row = document.createElement('div');
    row.className = 'fact';
    const content = document.createElement('span');
    if (item.categoria === 'preferencias') {
      const tag = document.createElement('small');
      tag.textContent = item.regla?.tipo === 'correo' ? 'Regla de correo' : 'Preferencia';
      content.append(tag);
    }
    content.append(document.createTextNode(item.contenido));
    const button = document.createElement('button');
    button.className = 'icon';
    button.setAttribute('aria-label','Borrar recuerdo');
    button.innerHTML = '<svg><use href="#trash"/></svg>';
    button.onclick = async () => {
      if (!confirm('¿Borrar este recuerdo? También se limpiará el contexto reciente.\n\n'+item.contenido)) return;
      try {
        await api('/memoria/'+encodeURIComponent(item.id),'DELETE');
        resetView();
        Panels.invalidate('correo');
        Panels.update();
        $('feedback').textContent = 'Recuerdo eliminado.';
        await listMemory();
      } catch(e) { $('feedback').textContent = e.message; }
    };
    row.append(content,button);
    $('facts').append(row);
  }
}
$('memory').onclick = async () => {
  live?.close();
  $('feedback').textContent = '';
  $('facts').textContent = 'Cargando…';
  settings.forEach(button => button.disabled = true);
  $('drawer').showModal();
  try { await listMemory(); }
  catch(e) { $('facts').textContent = e.message; }
  finally { settings.forEach(button => button.disabled = false); }
};
$('drawer').onclose = () => {clearPhones(); Panels.update();};
$('dismiss').onclick = () => $('drawer').close();
$('remember').onsubmit = async event => {
  event.preventDefault();
  const contenido = $('fact').value.trim();
  if (!contenido) return;
  try {
    const item = await api('/memoria','POST',{contenido,preferencia:$('preference').checked});
    if (item.regla?.tipo === 'correo') Panels.invalidate('correo');
    $('feedback').textContent = item.duplicado ? 'Ya lo recordaba.' : 'Recuerdo guardado.';
    $('fact').value = '';
    $('preference').checked = false;
    await listMemory();
  } catch(e) { $('feedback').textContent = e.message; }
};

function connection() {
  body.classList.toggle('offline',!navigator.onLine);
  $('connection').textContent = navigator.onLine ? 'En línea' : 'Sin conexión';
}
window.addEventListener('offline',connection);
window.addEventListener('online',connection);
connection();
volumeIcon();
clock();
setInterval(clock,15000);
Access.start();
