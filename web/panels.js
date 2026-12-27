'use strict';

const Panels = (() => {
  const tiles = new Map([...document.querySelectorAll('[data-tile]')].map(el => [el.dataset.tile, el]));
  const providers = {agenda:'Calendar',correo:'Gmail',salud:'WHOOP',musica:'Spotify'};
  const refresh = document.getElementById('refresh');
  const pending = new Map();
  const last = new Map();
  const stale = new Set();
  let generation = 0;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  const count = (n,one,many) => n + ' ' + (n === 1 ? one : many);
  const hour = iso => iso ? iso.slice(11,16) : 'Todo el día';
  const duration = h => {
    const minutes = Math.round(h*60);
    return Math.floor(minutes/60)+' h '+String(minutes%60).padStart(2,'0')+' min';
  };
  function gauge(value, unit, max=100) {
    const ring = el('span','gauge');
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 56 56');
    svg.setAttribute('aria-hidden','true');
    for (const fill of [false,true]) {
      const circle = document.createElementNS(ns,'circle');
      for (const [k,v] of Object.entries({cx:28,cy:28,r:24,pathLength:100})) circle.setAttribute(k,v);
      if (fill) circle.setAttribute('stroke-dasharray', Math.max(0,Math.min(100,100*value/max))+' 100');
      svg.append(circle);
    }
    ring.append(svg,el('strong','',value+unit));
    return ring;
  }

  function info(primary,secondary,cls='') {
    const column = el('span','tile-info '+cls);
    column.append(el('strong','',primary));
    if (secondary) column.append(el('span','',secondary));
    return column;
  }

  function draw(key, data) {
    const button = tiles.get(key);
    const slot = button.querySelector('.tile-content');
    slot.replaceChildren();
    button.dataset.result = data.estado;
    if (data.estado !== 'ok') {
      const label = {desconectado:'Conectar ', no_disponible:'Consultar ', esperando:'Cargando…'}[data.estado];
      slot.append(info(label+(data.estado === 'esperando' ? '' : providers[key]),
        data.estado === 'no_disponible' ? 'Actualización pendiente' : '', 'placeholder'));
      return;
    }
    const d = data.datos;
    if (key === 'agenda') {
      const timed = d.eventos.filter(e => e.inicio && Date.parse(e.fin || e.inicio) > Date.now());
      const next = timed[0] || d.eventos.find(e => !e.inicio);
      const when = next && next.inicio && Date.parse(next.inicio) <= Date.now() ? 'En curso' : next && hour(next.inicio);
      slot.append(next ? info(when,next.titulo) : info('Agenda libre',
        d.eventos.length ? 'Sin más eventos hoy' : 'Sin eventos hoy', 'short'));
    } else if (key === 'correo') {
      const n = d.urgentes+d.importantes;
      const sub = d.urgentes ? count(d.urgentes,'urgente','urgentes')+' · Últimas 24 h' :
        d.revisados ? 'De '+d.revisados+' sin leer · 24 h' : 'Últimas 24 h';
      slot.append(info(n ? count(n,'prioritario','prioritarios') : 'Sin prioritarios',sub,'short'));
      if (d.urgentes) slot.classList.add('urgent');
    } else if (key === 'salud') {
      if (Number.isFinite(d.recovery)) slot.append(gauge(Math.round(d.recovery),'%'));
      slot.append(info(d.recovery != null ? 'Recuperación' : 'WHOOP',
        d.sleep_hours != null ? duration(d.sleep_hours)+' de sueño' : 'Sueño pendiente','compact'));
    } else if (key === 'musica') {
      button.dataset.text = d.cancion ? '¿Qué está sonando en Spotify?' : 'Reanuda mi música en Spotify';
      if (d.cancion) {
        const eq = el('span','equalizer');
        if (d.sonando) eq.classList.add('playing');
        eq.setAttribute('aria-hidden','true');
        for (let i=0; i<7; i++) eq.append(el('i'));
        slot.append(eq,info(d.cancion,(d.sonando ? '' : 'En pausa · ')+(d.artista || 'Spotify'),'compact'));
      } else slot.append(info('Reanudar', 'En mi iPhone', 'short'));
    }
  }

  function render(key,data) {
    tiles.get(key).querySelector('.tile-content').classList.remove('urgent');
    draw(key,data);
    last.set(key,Date.now());
    stale.delete(key);
  }

  function busy() {
    refresh.setAttribute('aria-busy',String(pending.size>0));
  }

  async function load(key) {
    if (!name || document.hidden) return;
    pending.get(key)?.abort();
    const controller = new AbortController();
    pending.set(key,controller);
    busy();
    if (!last.has(key)) draw(key,{estado:'esperando'});
    const timeout = setTimeout(() => controller.abort(),18000);
    try {
      const result = await api('/panel/'+key,'GET',null,controller.signal);
      if (pending.get(key) === controller && name && !controller.signal.aborted) {
        render(key,result);
        return result;
      }
    } catch {
      if (pending.get(key) === controller && name) render(key,{estado:'no_disponible'});
    } finally {
      clearTimeout(timeout);
      if (pending.get(key) === controller) pending.delete(key);
      busy();
    }
  }

  async function update(force=false) {
    if (!name || document.hidden || document.body.classList.contains('chat')) return;
    const current = ++generation;
    const needed = key => !pending.has(key) && (force || stale.has(key) || !last.has(key) ||
      Date.now()-last.get(key) > (key==='musica' ? 30000 : 180000));
    const health = needed('salud') ? load('salud') : null;
    if (needed('musica')) load('musica');
    // Calendar y Gmail comparten el token de Google. Evitar dos renovaciones a la vez.
    if (needed('agenda')) await load('agenda');
    if (current === generation && needed('correo')) await load('correo');
    await health;
    if (current === generation && name) await Day.update();
  }

  function clear() {
    generation++;
    pending.forEach(controller => controller.abort());
    pending.clear();
    tiles.get('musica').dataset.text = '¿Qué está sonando en Spotify?';
    last.clear();
    stale.clear();
    busy();
    for (const button of tiles.values()) {
      button.querySelector('.tile-content').replaceChildren();
      delete button.dataset.result;
    }
  }

  function health(data) {
    const card = el('section','answer-panel metrics');
    card.append(el('h3','','WHOOP · Hoy'));
    const gauges = el('div','rings');
    for (const [label,value,unit,max] of [
      ['Recuperación',data.recovery,'%',100],
      ['Sueño',data.sleep_performance,'%',100],
      ['Esfuerzo',data.strain,'',21]
    ]) {
      if (!Number.isFinite(value)) continue;
      const block = el('div');
      block.append(gauge(max===21 ? Math.round(value*10)/10 : Math.round(value),unit,max),el('small','',label));
      gauges.append(block);
    }
    if (gauges.childElementCount) card.append(gauges);
    const details = el('div','health-detail');
    if (Number.isFinite(data.sleep_hours)) details.append(el('span','','Sueño · '+duration(data.sleep_hours)));
    if (Number.isFinite(data.hrv)) details.append(el('span','','VFC · '+Math.round(data.hrv)+' ms'));
    if (Number.isFinite(data.resting_heart_rate)) details.append(el('span','','Reposo · '+Math.round(data.resting_heart_rate)+' lpm'));
    if (details.childElementCount) card.append(details);
    return card.childElementCount > 1 ? card : null;
  }

  function agenda(data) {
    if (!data.eventos?.length) return null;
    const card = el('section','answer-panel schedule');
    const date = new Date(data.fecha+'T12:00:00').toLocaleDateString('es-MX',{day:'numeric',month:'long'});
    card.append(el('h3','','Agenda · '+date+' · CDMX'));
    for (const e of data.eventos) {
      const when = el('time','',hour(e.inicio));
      const line = el('div','appointment');
      if (e.inicio) when.dateTime = e.inicio;
      if (e.fin && Date.parse(e.fin)<Date.now()) line.classList.add('past');
      line.append(when,el('span','',e.titulo));
      card.append(line);
    }
    return card;
  }

  function music(data) {
    const card = el('section','answer-panel player');
    card.append(el('h3','',data.sonando ? 'Spotify · Reproduciendo' : 'Spotify · En pausa'),
      info(data.cancion || 'Sin canción activa',data.artista));
    if (data.duracion>0 && data.posicion!=null) {
      const bar = el('progress');
      bar.max = data.duracion;
      bar.value = data.posicion;
      bar.setAttribute('aria-label','Progreso al consultar la canción');
      card.append(bar);
    }
    const controls = el('div','player-actions');
    for (const [label,command] of !data.en_iphone ? [
      ['Reproducir en mi iPhone','Reanuda mi música en Spotify']
    ] : [
      ['Anterior','Canción anterior en Spotify'],
      data.sonando ? ['Pausar','Pausa mi música en Spotify'] : ['Reanudar','Reanuda mi música en Spotify'],
      ['Siguiente','Siguiente canción en Spotify']
    ]) {
      const button = el('button','',label);
      button.disabled = true;
      button.onclick = () => {
        live?.close();
        run(command);
      };
      controls.append(button);
    }
    card.append(controls);
    return card;
  }

  function answer(response,reply) {
    if (response.actualizar) {
      stale.add(response.actualizar);
      if (response.actualizar === 'musica') {
        document.querySelectorAll('.player-actions').forEach(b=>b.remove());
        load('musica').then(result => {
          if (!reply.isConnected || result?.estado !== 'ok') return;
          const card = music(result.datos);
          for (const button of card.querySelectorAll('button')) {
            button.disabled = !['idle','waiting'].includes(state);
          }
          reply.append(card);
          if (reply === messages.lastElementChild) reply.scrollIntoView({block:'nearest'});
        });
      }
    }
    const panel = response.panel;
    if (!panel || !tiles.has(panel.tipo)) return false;
    const key = panel.tipo;
    pending.get(key)?.abort();
    pending.delete(key);
    busy();
    render(key,{estado:'ok', datos:panel.datos});
    if (key === 'musica') document.querySelectorAll('.player-actions').forEach(b=>b.remove());
    const card = {salud:health, agenda, musica:music}[key]?.(panel.datos);
    if (!card) return false;
    if (key === 'salud') {
      const more = el('details','metric-description');
      more.append(el('summary','','Ver respuesta completa'),el('p','',response.resultado));
      card.append(more);
    }
    reply.replaceChildren(reply.firstChild,card);
    reply.scrollIntoView({block:'start'});
    return true;
  }

  refresh.onclick = () => { if (!pending.size) update(true); };
  document.addEventListener('visibilitychange',()=> { if (!document.hidden) update(); });
  window.addEventListener('online',()=>update(true));
  return {update, clear, answer, invalidate:key=>stale.add(key)};
})();
