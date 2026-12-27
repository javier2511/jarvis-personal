'use strict';
const Access = (() => {
  const get = id => document.getElementById(id);
  const note = get('accessNote'), face = get('face'), pin = get('pin');
  const passkeys = !!(window.isSecureContext && window.PublicKeyCredential && navigator.credentials);
  let busy = false, configured = false, context, controller, hiddenAt, serial = 0;

  async function request(path, data, method='POST') {
    const options = {method,cache:'no-store',credentials:'same-origin'};
    if (data) {
      options.headers = {'Content-Type':'application/json'};
      options.body = JSON.stringify(data);
    }
    const res = await fetch(path,options);
    const obj = await res.json();
    if (!res.ok) throw new Error(typeof obj.detail==='string' ? obj.detail : 'No pude verificar tu acceso.');
    return obj;
  }

  async function status(initial=false) {
    const seq = ++serial;
    get('checkAccess').hidden = true;
    try {
      const info = await request('/acceso/estado',null,'GET');
      if (seq!==serial || name) return;
      configured = info.activo;
      if (initial && configured && info.sesion) {
        const end = await fetch('/salir',{method:'POST'});
        if (!end.ok && end.status!==401) throw new Error();
      }
      if (initial && !configured && info.sesion) {
        try { await openSession(); return; } catch { /* Caducó la sesión. */ }
      }
      face.hidden = !configured || !passkeys;
      get('pinForm').hidden = !info.vinculado;
      get('linkDevice').hidden = info.vinculado;
      get('pairHelp').hidden = !configured;
      get('key').placeholder = configured ? 'Código de vinculación' : 'Clave de acceso';
      get('key').setAttribute('aria-label',get('key').placeholder);
      get('pinForm').querySelector('label').textContent = face.hidden ? 'Ingresa tu PIN' : 'O ingresa tu PIN';
      get('security').hidden = !configured;
      get('enroll').hidden = !passkeys;
    } catch {
      note.textContent = 'No pude conectar con Jarvis.';
      get('checkAccess').hidden = false;
    }
  }

  // El primer toque prepara el reproductor antes de esperar a Face ID o a la red.
  function prime() {
    if (muted || context) return;
    try {
      const Audio = window.AudioContext || window.webkitAudioContext;
      context = new Audio();
      context.resume().catch(()=>{});
    } catch { /* Se ofrece reproducción manual si el navegador la requiere. */ }
  }
  function stop() {
    controller?.abort();
    controller = null;
    if (context) context.close().catch(()=>{});
    context = null;
    get('playWelcome').hidden = true;
  }
  async function welcome() {
    if (muted || !name || document.hidden || state!=='idle') return stop();
    prime();
    const ctrl = controller = new AbortController();
    try {
      if (context?.state==='suspended') {
        await Promise.race([context.resume(),new Promise(resolve=>setTimeout(resolve,1200))]);
      }
      if (ctrl.signal.aborted || !context || context.state!=='running') throw new Error();
      const res = await fetch('/bienvenida',{method:'POST',cache:'no-store',signal:ctrl.signal});
      if (!res.ok || ctrl.signal.aborted) throw new Error();
      const buffer = await context.decodeAudioData(await res.arrayBuffer());
      if (ctrl.signal.aborted || !name || muted || document.hidden || state!=='idle') return;
      if (context.state !== 'running') throw new Error();
      const src = context.createBufferSource();
      src.buffer = buffer;
      src.connect(context.destination);
      src.onended = () => { if (controller===ctrl) stop(); };
      src.start();
    } catch {
      if (ctrl.signal.aborted) return;
      stop();
      if (name && !muted) get('playWelcome').hidden = false;
    }
  }
  get('playWelcome').onclick = () => { prime(); welcome(); };

  function bytes(value) {
    return Uint8Array.from(atob(value.replace(/-/g,'+').replace(/_/g,'/')), c=>c.charCodeAt(0));
  }
  function encoded(value) {
    if (!value) return null;
    return btoa(String.fromCharCode(...new Uint8Array(value))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  }
  async function credential(register) {
    const url = register ? '/acceso/registro' : '/acceso/llave';
    const opts = await request(url+'/opciones');
    opts.challenge = bytes(opts.challenge);
    if (opts.user) opts.user.id = bytes(opts.user.id);
    for (const entry of [...(opts.excludeCredentials || []),...(opts.allowCredentials || [])]) entry.id = bytes(entry.id);
    const key = register ? await navigator.credentials.create({publicKey:opts}) :
      await navigator.credentials.get({publicKey:opts});
    const response = {clientDataJSON:encoded(key.response.clientDataJSON)};
    const fields = register ? ['attestationObject'] : ['signature','authenticatorData','userHandle'];
    for (const field of fields) response[field] = encoded(key.response[field]);
    return request(url,{id:key.id,rawId:encoded(key.rawId),type:key.type,response});
  }
  function reason(e) {
    if (e.name==='InvalidStateError') return 'La llave ya está registrada. Prueba entrar con Face ID.';
    if (e instanceof DOMException) return 'No se completó la verificación. Puedes volver a intentarlo o usar tu PIN.';
    return e instanceof TypeError ? 'No pude conectar con Jarvis.' : e.message;
  }
  async function unlock(operation, pairing=false) {
    if (busy) return;
    busy = true;
    note.textContent = '';
    if (!pairing) prime();
    const controls = get('unlock').querySelectorAll('button,input');
    controls.forEach(el=>el.disabled=true);
    try {
      const result = await operation();
      pin.value = get('key').value = '';
      if (result.vinculado) {
        await status();
        note.textContent = 'Dispositivo vinculado. Ingresa tu PIN.';
        return;
      }
      await openSession();
      get('faceInvite').hidden = !(result.sugerir && passkeys);
      if (configured) welcome();
    } catch(e) {
      stop();
      await status();
      note.textContent = reason(e);
    } finally {
      pin.value = get('key').value = '';
      controls.forEach(el=>el.disabled=false);
      busy = false;
    }
  }
  get('login').onsubmit = e=>{
    e.preventDefault();
    unlock(()=>request('/acceso',{clave:get('key').value.trim()}),true);
  };
  get('pinForm').onsubmit = e=>{
    e.preventDefault();
    unlock(()=>request('/acceso/pin',{pin:pin.value}));
  };
  pin.oninput = ()=>{
    pin.value = pin.value.replace(/\D/g,'').slice(0,4);
    if (pin.value.length===4) get('pinForm').requestSubmit();
  };
  face.onclick = ()=>unlock(()=>credential(false));
  get('checkAccess').onclick = ()=>{note.textContent='';status(true);};

  async function enroll() {
    if (!name || busy) return;
    stop();
    stopMicrophones();
    busy = true;
    get('enroll').disabled = true;
    const result = get('drawer').open ? get('keyResult') : get('notice');
    result.textContent = 'Confirma la llave en tu dispositivo.';
    try {
      await credential(true);
      result.textContent = 'Llave registrada. Ya puedes usarla para entrar.';
      get('faceInvite').hidden = true;
    } catch(e) { result.textContent = reason(e); }
    finally { busy=false; get('enroll').disabled=false; }
  }
  get('faceInvite').onclick = get('enroll').onclick = enroll;
  get('forgetDevice').onclick = async ()=>{
    if (!confirm('Se cerrará la sesión y se quitará el acceso con PIN en este navegador. Necesitarás tu llave de acceso o la clave de vinculación para volver.')) return;
    try {
      await request('/acceso/dispositivo',null,'DELETE');
      lock();
    } catch(e) { get('keyResult').textContent=reason(e); }
  };
  document.addEventListener('visibilitychange',()=>{
    if (document.hidden) {
      if (name) stop();
      hiddenAt=Date.now();
    } else if (configured && name && hiddenAt && Date.now()-hiddenAt>=60000) {
      lock();
      fetch('/salir',{method:'POST'}).catch(()=>{});
    }
  });
  window.addEventListener('pagehide',()=>{ if (configured && name) lock(); });
  return {
    status,
    start:()=>status(true),
    stop,
    clear() {
      stop();
      get('security').open = false;
      get('faceInvite').hidden = true;
      pin.value = get('key').value = get('keyResult').textContent = note.textContent = '';
    }
  };
})();
