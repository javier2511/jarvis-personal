'use strict';
const Alerts = (() => {
  const get = id => document.getElementById(id);
  const dialog = get('alertsDialog'), form = get('alertForm'), feedback = get('alertFeedback');
  const tabs = dialog.querySelectorAll('[data-tab]');
  const toggle = get('pushToggle'), test = get('pushTest'), hint = get('pushHelp');
  const days = new Set();
  const fmt = new Intl.DateTimeFormat('es-MX',{timeZone:'America/Mexico_City',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  const date = value => fmt.format(value*1000);
  let generation = 0, version = 0, data, registration, device, timer, intent = location.hash === '#avisos';
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  function button(label, action, cls) {
    const el = node('button',label,cls);
    el.type = 'button';
    el.onclick = action;
    return el;
  }
  function section(id) {
    feedback.textContent = '';
    tabs.forEach(tab => {
      get(tab.dataset.tab).hidden = tab.dataset.tab !== id;
      tab.setAttribute('aria-pressed',String(tab.dataset.tab === id));
    });
    dialog.scrollTop = 0;
  }
  tabs.forEach(tab => tab.onclick = () => section(tab.dataset.tab));
  get('closeAlerts').onclick = () => dialog.close();
  get('newTask').onclick = () => { section('tasks'); get('taskTitle').focus(); };
  get('configure').onclick = () => section('options');
  function error(e) {
    if (!name) return;
    feedback.textContent = e.message;
    dialog.scrollTop = 0;
  }
  async function change(url, method, body, done) {
    const current = generation;
    try {
      await api(url,method,body);
      if (generation !== current) return;
      done?.();
      await refresh();
      Day.update();
    } catch(e) { error(e); }
  }
  const modify = (id,accion) => change('/pendientes/'+id,'PATCH',{accion});
  function taskActions(id, overdue, done) {
    const actions = node('div','','alert-actions');
    actions.append(button(done?'Reabrir':'Completar',() => modify(id,done?'reabrir':'completar')));
    if (overdue && !done) actions.append(button('En 15 min',() => modify(id,'posponer')));
    return actions;
  }
  function render() {
    const list = get('alertList'), tasks = get('taskList');
    const unread = data.avisos.filter(a => !a.leido).length;
    get('badge').hidden = !unread;
    get('badge').textContent = unread > 99 ? '99+' : String(unread);
    get('alerts').setAttribute('aria-label','Centro de avisos'+(unread?', '+unread+' sin leer':''));
    list.replaceChildren();
    tasks.replaceChildren();
    const labels = {cruces:['calendar','Cruce de horarios'],trafico:['route','Al trabajo'],recuperacion:['pulse','WHOOP'],pendiente:['bell','Pendiente']};
    for (const a of data.avisos) {
      const card = node('div','',a.leido?'alert-card read':'alert-card');
      card.dataset.kind = a.tipo;
      const [symbol,title] = labels[a.tipo];
      const tag = node('div',title,'alert-tag');
      const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
      const icon = document.createElementNS(svg.namespaceURI,'use');
      icon.setAttribute('href','#'+symbol);
      svg.append(icon);
      tag.prepend(svg);
      tag.append(node('time',date(a.creado)));
      card.append(tag,node('strong',a.titulo),node('p',a.texto));
      const actions = a.tipo==='pendiente' ? taskActions(a.clave,true,false) : node('div','','alert-actions');
      if (a.tipo==='cruces') actions.append(button('Ver pendientes',()=>section('tasks')));
      if (!a.leido) actions.append(button('Leído',()=>change('/avisos/'+a.id+'/leer','POST')));
      card.append(actions);
      list.append(card);
    }
    const active = data.pendientes.filter(t=>!t.hecha);
    if (!data.avisos.length) {
      const empty = node('div','','alert-card');
      const next = active.find(t=>t.vence);
      empty.append(node('div',next?'Próximo pendiente':'Bandeja al día','alert-tag'));
      empty.append(node('strong',next?.titulo || 'Sin avisos por ahora'));
      empty.append(node('p',next ? date(next.vence)+' · CDMX' : 'Prueba decir «Recuérdame en 30 minutos llamar a Ana» o configura los avisos de tráfico y recuperación.'));
      if (active.length) empty.append(button('Ver pendientes ('+active.length+')',()=>section('tasks'),'play'));
      list.append(empty);
    }
    tasks.append(node('h3','Por hacer · '+active.length));
    if (!active.length) tasks.append(node('p','No tienes pendientes.'));
    let completed = false;
    for (const t of data.pendientes) {
      if (t.hecha && !completed) {
        tasks.append(node('h3','Completados'));
        completed = true;
      }
      const overdue = t.vence && t.vence<=data.ahora && !t.hecha;
      const row = node('div','',t.hecha?'task-row done':'task-row');
      const actions = taskActions(t.id,overdue,t.hecha);
      actions.append(button('Eliminar',() => {
        if (confirm('¿Eliminar este pendiente?')) change('/pendientes/'+t.id,'DELETE');
      }));
      row.append(node('strong',t.titulo),node('small',t.hecha?'Completado':t.vence?
        (overdue?'Vencido · ':'')+date(t.vence)+' · CDMX':'Sin aviso',overdue?'due':''),actions);
      tasks.append(row);
    }
  }
  get('taskForm').onsubmit = async e => {
    e.preventDefault();
    const btn = get('taskForm').querySelector('button');
    btn.disabled = true;
    feedback.textContent = '';
    await change('/pendientes','POST',{titulo:get('taskTitle').value,vence:get('taskTime').value||null},()=>get('taskForm').reset());
    btn.disabled = false;
  };

  function updateDays() {
    [...get('workDays').children].forEach((btn,i)=>btn.setAttribute('aria-pressed',String(days.has(i))));
  }
  ['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'].forEach((day,i)=>{
    const btn = button(i===2?'X':day[0],()=>{
      if (days.has(i)) days.delete(i); else days.add(i);
      updateDays();
    });
    btn.setAttribute('aria-label',day);
    get('workDays').append(btn);
  });
  function settings() {
    for (const input of form.querySelectorAll('input')) {
      input[input.type==='checkbox'?'checked':'value'] = data.ajustes[input.name];
    }
    days.clear();
    data.ajustes.dias.forEach(i=>days.add(i));
    updateDays();
    get('saveAlerts').disabled = false;
    pushState();
  }
  form.onsubmit = async e => {
    e.preventDefault();
    if (!days.size) return error(new Error('Selecciona al menos un día de trabajo.'));
    const prefs = {dias:[...days]};
    for (const input of form.querySelectorAll('input')) {
      prefs[input.name] = input.type==='checkbox'?input.checked:input.type==='number'?Number(input.value):input.value;
    }
    get('saveAlerts').disabled = true;
    await change('/avisos/ajustes','POST',prefs,()=>{
      section('inbox');
      feedback.textContent = 'Ajustes guardados.';
    });
    get('saveAlerts').disabled = false;
  };

  function keyBytes(value) {
    const b64 = value.replace(/-/g,'+').replace(/_/g,'/');
    return Uint8Array.from(atob(b64), c=>c.charCodeAt(0));
  }
  async function pushState() {
    toggle.disabled = true;
    test.hidden = true;
    device = null;
    const current = generation;
    if (!('serviceWorker' in navigator && 'Notification' in window && 'PushManager' in window)) {
      hint.textContent = 'En iPhone con iOS 16.4 o posterior, agrega Jarvis a Inicio desde Safari y ábrelo desde su icono.';
      return;
    }
    try {
      registration = await navigator.serviceWorker.ready;
      const sub = await registration.pushManager.getSubscription();
      const id = sub && Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sub.endpoint))), b=>b.toString(16).padStart(2,'0')).join('');
      if (current !== generation) return;
      device = data.dispositivos.includes(id) ? id : null;
      const denied = Notification.permission==='denied';
      toggle.textContent = device?'Desactivar notificaciones':'Activar notificaciones';
      toggle.disabled = denied && !device;
      test.hidden = !device || denied;
      hint.textContent = denied ? 'Permite las notificaciones en los ajustes del dispositivo.' :
        device?'Activas incluso al cerrar sesión. La pantalla bloqueada solo muestra un aviso genérico.':
        'Recibe un aviso genérico aun con Jarvis cerrado. Los detalles se ven al entrar.';
    } catch { hint.textContent = 'Abre Jarvis desde Inicio o actualiza el navegador.'; }
  }
  toggle.onclick = async () => {
    toggle.disabled = true;
    const current = generation;
    try {
      if (device) {
        await api('/avisos/dispositivos/'+device,'DELETE');
        const sub = await registration.pushManager.getSubscription();
        await sub?.unsubscribe();
      } else {
        if ((await Notification.requestPermission())!=='granted') throw new Error('Permiso pendiente o bloqueado.');
        if (current !== generation) return;
        let sub = await registration.pushManager.getSubscription();
        const key = keyBytes(data.publica);
        if (sub && String(new Uint8Array(sub.options.applicationServerKey))!==String(key)) {
          await sub.unsubscribe();
          sub = null;
        }
        sub ||= await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
        if (current !== generation) return;
        await api('/avisos/dispositivos','POST',{endpoint:sub.endpoint,...sub.toJSON().keys});
      }
      await refresh();
    } catch(e) {
      error(e instanceof DOMException ? new Error('El navegador no pudo activar las notificaciones. Revisa sus permisos.') : e);
    } finally { if (current===generation) pushState(); }
  };
  test.onclick = async () => {
    test.disabled = true;
    try {
      await api('/avisos/dispositivos/'+device+'/prueba','POST');
      feedback.textContent = 'Prueba aceptada por el proveedor. Revisa tus notificaciones.';
    } catch(e) { error(e); }
    finally { test.disabled = false; }
  };

  async function refresh(init=false) {
    if (!name) return;
    const request = ++version;
    const result = await api('/avisos');
    if (version!==request || !name) return;
    data = result;
    render();
    if (init) settings();
  }
  function open(tab='inbox') {
    if (!name) { intent = true; return; }
    intent = false;
    if (location.hash==='#avisos') history.replaceState(null,'',location.pathname);
    stopMicrophones();
    dialog.showModal();
    section(tab);
    if (data) settings();
    refresh(true).catch(error);
  }
  get('alerts').onclick = () => open();
  navigator.serviceWorker?.addEventListener('message',event=>{
    if (event.data==='abrir-avisos') open();
  });
  function poll() {
    if (name && !document.hidden && (!dialog.open || !get('inbox').hidden)) refresh().catch(()=>{});
  }
  document.addEventListener('visibilitychange',poll);
  return {
    open,
    start() {
      clearInterval(timer);
      timer = setInterval(poll,30000);
      if (intent) open(); else poll();
    },
    link(reply) {
      reply.append(button('Ver pendientes',()=>open('tasks'),'play task-link'));
      poll();
    },
    clear() {
      generation++;
      version++;
      clearInterval(timer);
      dialog.close();
      data = device = null;
      get('badge').hidden = true;
      get('alerts').setAttribute('aria-label','Centro de avisos');
      get('alertList').replaceChildren();
      get('taskList').replaceChildren();
      get('taskForm').reset();
      form.reset();
      days.clear();
      updateDays();
      get('saveAlerts').disabled = toggle.disabled = true;
      test.hidden = true;
      feedback.textContent = '';
    }
  };
})();
