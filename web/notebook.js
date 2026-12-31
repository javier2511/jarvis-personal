'use strict';
const Notebook = (() => {
  const el = id => document.getElementById(id);
  const panel=el('notebook'), form=el('capture'), text=el('bookText'), due=el('bookTime');
  const pin=el('bookPin'), search=el('bookSearch'), status=el('bookStatus'), rows=el('bookRows');
  const kinds=form.querySelectorAll('[data-kind]'), filters=el('bookFilter').querySelectorAll('button');
  const zone={timeZone:'America/Mexico_City',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'};
  const stamp=new Intl.DateTimeFormat('es-MX',zone);
  const inputDate=new Intl.DateTimeFormat('es-MX',{...zone,month:'2-digit',day:'2-digit'});
  function taskTime(item) {
    if (!item?.vence) return '';
    const parts=Object.fromEntries(inputDate.formatToParts(item.vence*1000).map(p=>[p.type,p.value]));
    return parts.year+'-'+parts.month+'-'+parts.day+'T'+parts.hour+':'+parts.minute;
  }
  const norm=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
  let filter, kind, entry, data, generation=0, busy=false, draftId;
  function node(tag, value, cls) {
    const n=document.createElement(tag);
    if (value) n.textContent=value;
    if (cls) n.className=cls;
    return n;
  }
  function button(label, cls, action) {
    const n=node('button',label,cls);
    n.type='button';
    n.onclick=action;
    return n;
  }
  function choose(value) {
    kind=value;
    const task=kind==='tareas';
    form.dataset.type=value;
    for (const b of kinds) b.setAttribute('aria-pressed',String(b.dataset.kind===value));
    el('dueField').hidden=!task;
    el('pinField').hidden=task;
    text.placeholder=task?'¿Qué necesitas hacer?':'¿Qué quieres recordar?';
    text.maxLength=task?180:12000;
    el('bookSave').textContent=entry?'Guardar cambios':task?'Crear tarea':'Guardar nota';
  }
  function editor(value, item=null) {
    if (item && (text.value || pin.checked || due.value) && !confirm('¿Descartar el borrador para editar este registro?')) return;
    entry=item;
    draftId=item?.id || crypto.randomUUID();
    form.reset();
    form.classList.toggle('editing',!!entry);
    el('bookCancel').hidden=el('bookDelete').hidden=!entry;
    el('bookList').hidden=!!entry;
    for (const b of kinds) b.disabled=!!entry && b.dataset.kind!==value;
    choose(value);
    text.value=item?.texto ?? item?.titulo ?? '';
    due.value=taskTime(item);
    pin.checked=!!item?.fijada;
    status.textContent='';
    panel.scrollTop=0;
  }
  function select(value) {
    filter=value;
    for (const b of filters) b.setAttribute('aria-pressed',String(b.dataset.filter===filter));
    if (!text.value && !due.value && !pin.checked) choose(filter==='tareas'?'tareas':'notas');
    render();
  }
  function taskRow(t) {
    const row=node('div',null,'bookTask'+(t.hecha?' done':''));
    const check=button(t.hecha?'✓':'','bookCheck',()=>save('/pendientes/'+t.id,'PATCH',
      {accion:t.hecha?'reabrir':'completar'},t.hecha?'Tarea reabierta sin aviso.':'Tarea completada.'));
    check.setAttribute('aria-label',(t.hecha?'Reabrir ':'Completar ')+t.titulo);
    const body=t.hecha?node('div',null,'taskBody'):button(null,'taskBody',()=>editor('tareas',t));
    body.append(node('strong',t.titulo));
    if (t.vence && !t.hecha) {
      const late=t.vence<=data.ahora;
      body.append(node('small',(late?'Vencida · ':'')+stamp.format(t.vence*1000)+' · CDMX',late?'late':''));
    }
    row.append(check,body);
    if (t.hecha) row.append(button('Eliminar','removeDone',()=>{
      if (confirm('¿Eliminar la tarea completada?')) save('/pendientes/'+t.id,'DELETE',null,'Tarea eliminada.');
    }));
    return row;
  }
  function render() {
    rows.replaceChildren();
    if (!data) return;
    const q=norm(search.value.trim());
    const notes=data.notas.filter(n=>norm(n.texto).includes(q));
    const tasks=data.tareas.filter(t=>norm(t.titulo).includes(q));
    const active=tasks.filter(t=>!t.hecha), done=tasks.filter(t=>t.hecha);
    if (filter!=='notas') {
      const head=node('h3','Por hacer · '+active.length);
      const short=filter==='todo' && active.length>3 && !q;
      if (short) head.append(button('Ver todas','',()=>select('tareas')));
      rows.append(head);
      for (const t of short?active.slice(0,3):active) rows.append(taskRow(t));
      if (!active.length) rows.append(node('p',q?'Sin tareas que coincidan.':'No tienes tareas pendientes.'));
    }
    if (filter!=='tareas') {
      rows.append(node('h3','Notas · '+notes.length));
      for (const n of notes) {
        const card=button(null,'bookNote',()=>editor('notas',n));
        const [title,...body]=n.texto.split('\n');
        card.append(node('strong',title));
        if (body.length) card.append(node('span',body.join('\n').trim()));
        const meta=node('small',stamp.format(n.modificada));
        if (n.fijada) meta.prepend(node('b','Fijada'));
        card.append(meta);
        rows.append(card);
      }
      if (!notes.length) rows.append(node('p',q?'Sin notas que coincidan.':'Aquí aparecerán tus notas. Prueba decir «Jarvis, guarda una nota, estacionamiento B14».'));
    }
    if (filter!=='notas' && done.length) {
      const group=node('details');
      group.open=!!q;
      group.append(node('summary','Completadas · '+done.length));
      for (const t of done) group.append(taskRow(t));
      rows.append(group);
    }
  }
  function waiting(value) {
    busy=value;
    form.inert=el('bookList').inert=value;
    el('bookClose').disabled=value;
    panel.setAttribute('aria-busy',String(value));
  }
  async function load(message='') {
    const request=++generation;
    status.textContent=message || 'Actualizando…';
    try {
      const result=await api('/notas');
      if (request!==generation || !name || !panel.open) return;
      data=result;
      render();
      status.textContent=message;
    } catch (e) {
      if (request===generation) status.textContent=message+' '+e.message;
    }
  }
  async function save(path,method,payload,message,reset=false) {
    if (busy || !name || !panel.open) return;
    waiting(true);
    const request=++generation;
    try {
      await api(path,method,payload);
      if (request!==generation || !name || !panel.open) return;
      if (path.startsWith('/pendientes')) { Alerts.poll(); Day.update(); }
      if (reset) {
        search.value='';
        if (filter!=='todo') select(kind);
        editor(kind);
      }
      await load(message);
    } catch (e) {
      if (request===generation) status.textContent=e.message;
    } finally { waiting(false); }
  }
  form.onsubmit=e=>{
    e.preventDefault();
    const value=text.value.trim();
    if (!value) { status.textContent='Escribe algo antes de guardar.'; return text.focus(); }
    if (kind==='tareas') {
      if (value.length>180) { status.textContent='La tarea admite hasta 180 caracteres.'; return; }
      const payload={titulo:value,vence:due.value||null};
      if (entry) Object.assign(payload,{anterior:entry.titulo,aviso_anterior:entry.vence});
      save(entry?'/pendientes/'+entry.id:'/pendientes',entry?'PUT':'POST',payload,'Tarea guardada.',true);
    } else {
      save('/notas/'+draftId,'PUT',{texto:value,fijada:pin.checked,version:entry?.version||0},'Nota guardada.',true);
    }
  };
  el('bookDelete').onclick=()=>{
    if (!entry || !confirm(kind==='tareas'?'¿Eliminar esta tarea y su aviso?':'¿Eliminar esta nota?')) return;
    const path=kind==='tareas'?'/pendientes/'+entry.id:'/notas/'+entry.id+'?version='+entry.version;
    save(path,'DELETE',null,kind==='tareas'?'Tarea eliminada.':'Nota eliminada.',true);
  };
  el('bookCancel').onclick=()=>editor(kind);
  for (const b of kinds) b.onclick=()=>{
    if (!entry) {
      choose(b.dataset.kind);
      status.textContent='';
    }
  };
  for (const b of filters) b.onclick=()=>select(b.dataset.filter);
  el('bookRefresh').onclick=()=>load();
  search.oninput=render;
  function clear() {
    generation++;
    data=entry=null;
    rows.replaceChildren();
    form.reset();
    status.textContent=search.value='';
    waiting(false);
    if (panel.open) panel.close();
  }
  function open(value='todo',message='') {
    if (!name || panel.open) return;
    stopMicrophones();
    Access.stop();
    editor(value==='tareas'?'tareas':'notas');
    select(value);
    panel.showModal();
    load(message);
  }
  function start() {
    const value={'#libreta':'todo','#notas':'notas','#tareas':'tareas'}[location.hash];
    if (value && name && !panel.open) {
      history.replaceState(null,'',location.pathname);
      open(value);
    }
  }
  function close() {
    if (busy) return;
    const changed=text.value!==(entry?.texto??entry?.titulo??'') || due.value!==taskTime(entry) || pin.checked!==!!entry?.fijada;
    if (!changed || confirm('¿Descartar los cambios sin guardar?')) clear();
  }
  el('openBook').onclick=()=>open();
  el('bookClose').onclick=close;
  panel.oncancel=e=>{e.preventDefault();close();};
  window.addEventListener('hashchange',start);
  return {start,clear,open};
})();
