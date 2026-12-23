'use strict';
const Day = (() => {
  const get = id => document.getElementById(id);
  const dialog = get('dayDialog'), root = get('dayContent'), next = get('nextStep');
  const labels = {agenda:'Agenda',pendientes:'Pendientes',correo:'Correo',salud:'WHOOP',trafico:'Tráfico'};
  let serial = 0, current;
  function el(tag, text, cls) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  }
  function go(tipo) {
    if (!name || !['idle','waiting'].includes(state)) return;
    dialog.close();
    live?.close();
    if (tipo==='pendientes') Alerts.open('tasks');
    else if (tipo==='trafico') Alerts.open('options');
    else document.querySelector('[data-tile="'+tipo+'"]')?.click();
  }
  function shortcut(tipo) {
    const link = el('button',labels[tipo],'day-action');
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    const icon = document.createElementNS(svg.namespaceURI,'use');
    icon.setAttribute('href','#corner');
    svg.append(icon);
    link.append(svg);
    link.disabled = !['idle','waiting'].includes(state);
    link.onclick = () => go(tipo);
    return link;
  }
  function moveButton(task,box) {
    const btn = el('button','Adelantar aviso a las '+task.hora,'day-action advance-task');
    btn.disabled = !['idle','waiting'].includes(state);
    btn.onclick = async () => {
      if (!confirm('¿Cambiar el recordatorio de «'+task.titulo+'» a las '+task.hora+' de hoy (CDMX)?')) return;
      btn.disabled = true;
      const {id,vence,nueva} = task;
      try {
        const plan = await api('/contexto/adelantar','POST',{id,vence,nueva});
        if (!name) return;
        ++serial;
        render(plan);
        if (dialog.open) {
          get('dayTime').textContent = 'Aviso adelantado a las '+task.hora;
          dialog.scrollTop = 0;
        } else {
          btn.replaceWith(el('p','Aviso adelantado a las '+task.hora+' · CDMX'));
        }
      } catch(e) {
        if (name) btn.replaceWith(el('p',e.message));
      }
    };
    box.append(btn);
  }
  function card(item, caption, kind) {
    const box = el('div', null, 'day-card '+kind);
    const heading = el('div', caption, 'day-label');
    heading.append(shortcut(item.tipo));
    box.append(heading,el('strong',item.titulo),el('p',item.motivo));
    if (item.adelantar) moveButton(item.adelantar,box);
    return box;
  }
  function build(plan, tema='prioridad') {
    const view = el('section',null,'day-view');
    const main = plan.prioridad;
    const actions = {
      prioridad:()=>view.append(card(main,'Ahora','main-step')),
      hueco:()=>view.append(card(plan.hueco,'Siguiente espacio','gap-step')),
      cruces:()=>{
        if (!plan.total_cruces && tema==='cruces') view.append(el('p',plan.agenda_completa ?
          'Sin cruces en los horarios disponibles de hoy.' : 'Actualiza la agenda para comprobar los cruces.'));
        for (const item of plan.cruces) {
          if (tema!=='cruces' && item.motivo===main.motivo) continue;
          view.append(card(item.motivo===main.motivo ? main : item,'Horarios','overlap'));
        }
        if (plan.total_cruces>plan.cruces.length) view.append(el('p','Se muestran los primeros cinco cruces de '+plan.total_cruces+'.'));
      }
    };
    for (const key of new Set([tema,'prioridad','hueco','cruces'])) {
      if (tema==='cruces' && key==='prioridad' && plan.cruces.some(c=>c.motivo===main.motivo)) continue;
      actions[key]();
    }
    if (plan.detalle.length) {
      view.append(el('h3','También hoy'));
      for (const item of plan.detalle) {
        const row = el('button', null,'day-row day-action');
        row.disabled = !['idle','waiting'].includes(state);
        row.onclick = () => go(item.tipo);
        const column = el('span');
        column.append(el('strong',item.titulo),el('small',item.motivo));
        row.append(column,el('span',labels[item.tipo]));
        view.append(row);
      }
    }
    const note = el('div',null,'day-note');
    if (plan.faltantes.length) note.append(el('p',plan.faltantes.join(' · ')));
    note.append(el('p','Horario de CDMX. Los espacios excluyen los eventos con hora y el trayecto estimado. No se reserva tiempo automáticamente.'));
    view.append(note);
    return view;
  }
  function render(plan) {
    current = plan;
    next.textContent = plan.prioridad.titulo;
    get('focus').dataset.conflict = plan.cruces.some(c=>c.motivo===plan.prioridad.motivo) ? 'yes' : 'no';
    get('dayTime').textContent = 'Plan de las '+plan.hora+' · CDMX';
    if (dialog.open) root.replaceChildren(build(plan));
  }
  async function update() {
    if (!name || document.hidden) return;
    const request = ++serial;
    try {
      const plan = await api('/contexto');
      if (serial===request && name) render(plan);
    } catch {
      if (serial!==request || !name) return;
      current = null;
      root.replaceChildren();
      get('dayTime').textContent = 'No pude cargar el plan.';
      next.textContent = 'Ver prioridades';
    }
  }
  get('focus').onclick = () => {
    stopMicrophones();
    dialog.showModal();
    dialog.scrollTop = 0;
    if (current) root.replaceChildren(build(current));
    else get('dayTime').textContent = 'Revisando tu día…';
    update();
  };
  get('closeDay').onclick = () => dialog.close();
  get('refreshDay').onclick = async () => {
    get('refreshDay').disabled = true;
    get('dayTime').textContent = 'Consultando paneles…';
    try { await Panels.update(true); }
    finally { get('refreshDay').disabled = false; }
  };
  setInterval(()=>{
    if (!document.body.classList.contains('chat') && !dialog.open) update();
  },60000);
  return {
    update,
    answer(data, reply) {
      const plan = data.panel.datos;
      render(plan);
      const time = el('small','Mi día · '+plan.hora+' CDMX','day-stamp');
      reply.replaceChildren(reply.firstChild,time,build(plan,data.panel.tema));
      reply.scrollIntoView({block:'start'});
    },
    clear() {
      serial++;
      current = null;
      dialog.close();
      next.textContent = 'Ver prioridades';
      delete get('focus').dataset.conflict;
      root.replaceChildren();
      get('dayTime').textContent = '';
    }
  };
})();
