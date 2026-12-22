'use strict';
const $ = id => document.getElementById(id);
const body = document.body;
const audio = $('audio');
const messages = $('messages');
let name = '';
let muted = localStorage.getItem('jarvis-silencio') === '1';
let recorder, timer, cancelSpeech, idleTimer;
let state = 'idle';

function setState(next) {
  state = body.dataset.state = next;
  const labels = {
    idle: 'Toca para hablar', listening: 'Escuchando · Toca para terminar',
    thinking: 'Pensando…', requesting: 'Activando micrófono…',
    speaking: 'Toca para interrumpir', loading: 'Preparando voz…'
  };
  $('status').textContent = labels[next];
  for (const id of ['reactor','voice','record']) {
    $(id).disabled = !['idle','listening','speaking'].includes(next) || !name;
    $(id).setAttribute('aria-label', labels[next]);
  }
  document.querySelectorAll('#shortcuts button, #command .send, #memory, #restart, #logout')
    .forEach(button => button.disabled = next !== 'idle');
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
  messages.replaceChildren();
  body.classList.remove('chat');
  $('text').value = '';
  $('notice').textContent = '';
}

function lock() {
  clearTimeout(idleTimer);
  cancelSpeech?.();
  name = '';
  $('drawer').close();
  $('preference').checked = false;
  $('facts').replaceChildren();
  $('fact').value = '';
  $('feedback').textContent = '';
  resetView();
  body.classList.add('locked');
  setState('idle');
  clock();
}

async function api(url, method='GET', data) {
  const options = {method, cache:'no-store'};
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
  if (response.status === 401) {
    lock();
    throw new Error(url === '/acceso' ? 'Clave incorrecta.' : 'Inicia sesión para continuar.');
  }
  if (!response.ok) throw new Error('No se pudo completar la solicitud. Inténtalo de nuevo.');
  clearTimeout(idleTimer);
  if (url !== '/salir') idleTimer = setTimeout(lock,30*60*1000);
  return url === '/voz' ? response.blob() : response.json();
}

function message(text, user=false) {
  body.classList.add('chat');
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
}

$('login').onsubmit = async event => {
  event.preventDefault();
  $('notice').textContent = '';
  try {
    await api('/acceso','POST',{clave:$('key').value.trim()});
    await openSession();
  } catch (e) {
    $('notice').textContent = e.message;
  } finally {
    $('key').value = '';
  }
};

$('logout').onclick = async () => {
  try {
    setState('thinking');
    await api('/salir','POST');
    lock();
  } catch(e) { setState('idle'); $('notice').textContent = e.message; }
};

$('restart').onclick = async () => {
  setState('thinking');
  try {
    await api('/conversacion','DELETE');
    resetView();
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
  if (muted) cancelSpeech?.();
};

async function speak(text) {
  setState('loading');
  const blob = await api('/voz','POST',{texto:text});
  if (muted) return false;
  return playVoice(blob);
}

async function playVoice(blob) {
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
      try { await playVoice(blob); }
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

function showEmails({encabezado, mensajes}) {
  const reply = message(encabezado);
  reply.classList.add('mail-list');
  for (const mail of mensajes) {
    const item = document.createElement('section');
    const subject = document.createElement('strong');
    subject.textContent = mail.asunto;
    const sender = document.createElement('small');
    sender.textContent = mail.remitente;
    const preview = document.createElement('p');
    preview.textContent = mail.resumen;
    item.append(subject, sender, preview);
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
    reply.append(item);
  }
  reply.scrollIntoView({block:'start'});
  return reply;
}

async function run(text, recording) {
  $('notice').textContent = '';
  setState('thinking');
  if (text) message(text,true);
  let emailList = false;
  try {
    const data = recording ? await api('/audio','POST',recording) : await api('/comando','POST',{texto:text});
    if (!text) message(data.usuario,true);
    emailList = Boolean(data.correos?.mensajes?.length);
    const reply = emailList ? showEmails(data.correos) : message(data.resultado);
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
        button.disabled = true;
        try {
          const result = await api('/accion-despues','POST',{accion_id:data.accion_id});
          button.textContent = result.ok ? result.resultado[0] : 'No pude iniciar Spotify.';
        } catch { button.textContent = 'Acción no disponible. Pide música de nuevo.'; }
      };
      button.hidden = !muted;
      reply.append(button);
      // El modo silencioso y las interrupciones no deben iniciar música.
      try {
        if (!muted && await speak(spoken)) await button.onclick();
      } finally {
        button.hidden = false;
      }
    } else if (!muted) {
      await speak(spoken);
    }
  } catch(e) {
    if (name) {
      if (['loading','speaking'].includes(state)) {
        $('notice').textContent = 'No pude reproducir la voz. La respuesta está en pantalla.';
      } else message(e.message);
    }
  } finally {
    if (!emailList) messages.scrollTop = messages.scrollHeight;
    setState('idle');
  }
}

$('command').onsubmit = event => {
  event.preventDefault();
  const text = $('text').value.trim();
  if (!text || state !== 'idle') return;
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
    const {service, text} = button.dataset;
    setState('thinking');
    try {
      const status = await api('/' + service + '/status');
      if (!status.conectado) {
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

async function microphone() {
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
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio:true});
    const type = ['audio/mp4','audio/webm;codecs=opus','audio/webm','audio/ogg']
      .find(t => MediaRecorder.isTypeSupported(t));
    recorder = new MediaRecorder(stream,type ? {mimeType:type} : undefined);
    const chunks = [];
    recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    recorder.onstop = () => {
      clearTimeout(timer);
      stream.getTracks().forEach(track => track.stop());
      if (!chunks.length) {
        $('notice').textContent = 'No escuché audio. Vuelve a intentarlo.';
        return setState('idle');
      }
      const form = new FormData();
      const mime = recorder.mimeType || chunks[0].type;
      const ext = mime.includes('mp4') ? 'm4a' : mime.includes('ogg') ? 'ogg' : 'webm';
      form.append('audio',new Blob(chunks,{type:mime}),'voz.'+ext);
      run('',form);
    };
    recorder.start();
    setState('listening');
    timer = setTimeout(() => { if (state === 'listening') microphone(); },60000);
  } catch {
    stream?.getTracks().forEach(track => track.stop());
    $('notice').textContent = 'No pude usar el micrófono. Revisa el permiso o escribe tu mensaje.';
    setState('idle');
  }
}
for (const id of ['reactor','voice','record']) $(id).onclick = microphone;

async function listMemory() {
  const facts = await api('/memoria');
  $('facts').replaceChildren();
  if (!facts.length) $('facts').textContent = 'Aún no hay recuerdos guardados.';
  for (const item of facts) {
    const row = document.createElement('div');
    row.className = 'fact';
    const content = document.createElement('span');
    if (item.categoria === 'preferencias') {
      const tag = document.createElement('small');
      tag.textContent = 'Preferencia';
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
        $('feedback').textContent = 'Recuerdo eliminado.';
        await listMemory();
      } catch(e) { $('feedback').textContent = e.message; }
    };
    row.append(content,button);
    $('facts').append(row);
  }
}
$('memory').onclick = async () => {
  $('feedback').textContent = '';
  $('facts').textContent = 'Cargando…';
  $('drawer').showModal();
  try { await listMemory(); }
  catch(e) { $('facts').textContent = e.message; }
};
$('dismiss').onclick = () => $('drawer').close();
$('remember').onsubmit = async event => {
  event.preventDefault();
  const contenido = $('fact').value.trim();
  if (!contenido) return;
  try {
    const item = await api('/memoria','POST',{contenido,preferencia:$('preference').checked});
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
openSession().catch(e => {
  if (!e.message.startsWith('Inicia sesión')) $('notice').textContent = e.message;
});
