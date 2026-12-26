'use strict';
const Studio = (() => {
  const get = id => document.getElementById(id);
  const modal = get('studio'), player = get('samplePlayer'), note = get('studioFeedback');
  const voiceButtons = [...modal.querySelectorAll('[data-profile],[data-tempo]')];
  const preview = get('listenPreview'), pair = get('pairCar');
  let prefs, link, key, version = 0;
  get('connectUrl').textContent = location.origin+'/car/conectar';
  get('endUrl').textContent = location.origin+'/car/desconectar';
  function clearSound() {
    player.pause();
    player.removeAttribute('src');
    player.load();
    player.hidden = get('saveSample').hidden = true;
    get('downloadVoice').removeAttribute('href');
    if (link) URL.revokeObjectURL(link);
    link = null;
  }
  function clearKey() {
    key = '';
    get('carSecret').hidden = get('keyCar').hidden = true;
    get('keyCar').textContent = '';
    get('revealCar').textContent = 'Mostrar clave';
  }
  function clear() {
    version++;
    prefs = null;
    note.textContent = get('sampleScript').textContent = get('carSeen').textContent = get('linkState').textContent = '';
    clearKey();
    clearSound();
    modal.close();
  }
  function tab(car) {
    player.pause();
    get('voiceLab').hidden = car;
    get('carLab').hidden = !car;
    get('showVoices').setAttribute('aria-pressed',String(!car));
    get('showCar').setAttribute('aria-pressed',String(car));
    modal.scrollTop = 0;
    note.textContent = '';
  }
  function updateButtons() {
    voiceButtons.forEach(btn=>{
      const attr = btn.dataset.profile ? 'voz' : 'ritmo';
      btn.setAttribute('aria-pressed',String(prefs?.[attr] === (btn.dataset.profile || btn.dataset.tempo)));
    });
  }
  function status(data) {
    get('sampleScript').textContent = '«'+data.frase+'»';
    get('linkState').textContent = data.enlazado ? 'Clave activa' : 'Sin enlace';
    get('carSeen').textContent = !data.listo ? 'Escucha una muestra y guarda tu voz antes de crear la clave.' :
      data.ultimo ? (data.evento==='conectar' ? 'Última conexión' : 'Última desconexión')+' · '+
        new Date(data.ultimo).toLocaleString('es-MX',{timeZone:'America/Mexico_City'})+' CDMX' :
        'Todavía no recibo llamadas del atajo.';
    pair.textContent = data.enlazado ? 'Cambiar clave' : 'Crear clave de coche';
    pair.dataset.active = String(data.enlazado);
    pair.hidden = !data.listo;
    get('unlinkCar').hidden = !data.enlazado;
  }
  async function work(job) {
    const run = ++version;
    const buttons = modal.querySelectorAll('button:not(#closeStudio)');
    buttons.forEach(b=>b.disabled = true);
    note.textContent = '';
    const active = () => modal.open && run===version && name;
    try { await job(active); }
    catch(e) {
      if (active()) {
        note.textContent = e.message;
        modal.scrollTop = 0;
      }
    } finally {
      if (active()) {
        buttons.forEach(b=>b.disabled = false);
        preview.disabled = !prefs;
        pair.disabled = !prefs;
      }
    }
  }
  function refresh(active) {
    return api('/voz/perfil').then(data=>{
      if (!active()) return;
      if (!prefs) prefs = data.perfil;
      status(data);
      updateButtons();
    });
  }
  function open(car) {
    if (!name || modal.open) return;
    stopMicrophones();
    get('drawer').close();
    modal.showModal();
    tab(car);
    work(refresh);
  }
  get('openStudio').onclick = () => open(false);
  get('closeStudio').onclick = () => modal.close();
  modal.onclose = clear;
  get('showVoices').onclick = () => tab(false);
  get('showCar').onclick = () => tab(true);
  get('refreshCar').onclick = () => work(refresh);
  voiceButtons.forEach(btn => btn.onclick = () => {
    if (!prefs) return;
    clearSound();
    if (btn.dataset.profile) prefs.voz = btn.dataset.profile;
    else prefs.ritmo = btn.dataset.tempo;
    updateButtons();
    note.textContent = '';
  });
  preview.onclick = () => work(async active => {
    clearSound();
    preview.textContent = 'Preparando audio…';
    try {
      const blob = await api('/voz/muestra','POST',prefs);
      if (!active()) return;
      link = URL.createObjectURL(blob);
      player.src = get('downloadVoice').href = link;
      player.hidden = get('saveSample').hidden = false;
      player.scrollIntoView({block:'nearest'});
      try { await player.play(); }
      catch { if (active()) note.textContent = 'Pulsa reproducir en el audio para escucharlo.'; }
    } finally { preview.textContent = 'Escuchar muestra'; }
  });
  get('useVoice').onclick = () => work(async active => {
    const data = await api('/voz/perfil','POST',prefs);
    if (!active()) return;
    status(data);
    player.pause();
    tab(true);
    note.textContent = 'Voz guardada para el chat, manos libres y CarPlay.';
  });
  pair.onclick = () => {
    if (pair.dataset.active==='true' && !confirm('La clave anterior dejará de funcionar. ¿Crear una nueva?')) return;
    work(async active=>{
      clearKey();
      const result = await api('/car/enlace','POST');
      if (!active()) return;
      key = result.clave;
      get('carSecret').hidden = false;
      await refresh(active);
    });
  };
  get('unlinkCar').onclick = () => {
    if (!confirm('¿Desactivar la clave del coche? El atajo dejará de funcionar.')) return;
    work(async active => {
      await api('/car/enlace','DELETE');
      if (!active()) return;
      clearKey();
      await refresh(active);
    });
  };
  get('revealCar').onclick = () => {
    const field = get('keyCar');
    field.hidden = !field.hidden;
    field.textContent = field.hidden ? '' : key;
    get('revealCar').textContent = field.hidden ? 'Mostrar clave' : 'Ocultar clave';
  };
  async function copy(text,btn) {
    const label = btn.textContent;
    try { await navigator.clipboard.writeText(text); btn.textContent = 'Copiado'; }
    catch { btn.textContent = 'Selecciona y copia el texto manualmente'; }
    setTimeout(()=>{btn.textContent = label;},2200);
  }
  get('copySecret').onclick = e => copy(key,e.currentTarget);
  modal.querySelectorAll('[data-copy]').forEach(btn=>btn.onclick = ()=>copy(get(btn.dataset.copy).textContent,btn));
  function start() {
    if (name && ['#voz','#carplay'].includes(location.hash)) {
      open(location.hash==='#carplay');
      history.replaceState(null,'',location.pathname);
    }
  }
  window.addEventListener('hashchange',start);
  return {clear,start};
})();
