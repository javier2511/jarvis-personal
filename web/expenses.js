'use strict';
const Expenses = (() => {
  const el = id => document.getElementById(id);
  const panel = el('expenses'), ledger = el('ledger'), form = el('expenseForm');
  const note = el('expenseNote'), amount = el('expenseAmount'), partial = el('expensePartial');
  const fmt = new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN'});
  const money = cents => fmt.format(cents/100);
  const parse = str => {
    const raw=str.trim();
    const clean=/^\d{1,3}(,\d{3})+(\.\d{1,2})?$/.test(raw)?raw.replaceAll(',',''):raw;
    const match = /^(\d{1,7})(?:[.,](\d{1,2}))?$/.exec(clean);
    return match ? Number(match[1])*100 + Number((match[2]||'').padEnd(2,'0')) : null;
  };
  const monthName = new Intl.DateTimeFormat('es-MX',{month:'long',year:'numeric'});
  const dayName = new Intl.DateTimeFormat('es-MX',{day:'numeric',month:'short'});
  const title = str => str[0].toUpperCase()+str.slice(1);
  let data, entry, seq=0, saving=false;
  function choice(id,value) {
    const group = el(id);
    if (value) {
      group.dataset.value = value;
      for (const b of group.children) b.setAttribute('aria-pressed',String(b.dataset.value===value));
    }
    return group.dataset.value;
  }
  for (const group of panel.querySelectorAll('.choiceRow')) {
    for (const button of group.children) button.onclick = ()=>{
      choice(group.id,button.dataset.value);
      if (group.id==='expenseFilters') list();
      else preview();
    };
  }
  function create(tag, text, style) {
    const element = document.createElement(tag);
    if (text) element.textContent = text;
    if (style) element.className = style;
    return element;
  }
  function list() {
    const filter=choice('expenseFilters'), root=el('movements');
    root.replaceChildren();
    el('myAdvances').setAttribute('aria-pressed',String(filter==='adelanto'));
    el('addExpense').lastChild.textContent=filter==='adelanto'?'Nuevo adelanto':'Nuevo gasto';
    for (const item of data.movimientos) {
      if (filter!=='todos' && filter!==item.tipo) continue;
      const row = create('button',null,'movement');
      row.dataset.kind = item.tipo;
      const [symbol,detail] = {
        personal:['wallet','Personal · '+item.categoria],
        adelanto:['moneyAdvance','Pagué por ella · '+item.categoria],
        compartido:['moneyPeople',(item.pago==='yo'?'Pagué yo':'Pagó ella')+' · '+item.categoria],
        abono:['moneySwap',item.pago==='yo'?'Le aboné':'Me abonó']
      }[item.tipo];
      const icon = create('span',null,'movementIcon');
      const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
      const use = document.createElementNS(svg.namespaceURI,'use');
      use.setAttribute('href','#'+symbol);
      svg.append(use);
      icon.append(svg);
      const info=create('span'), values=create('span');
      info.append(create('strong',item.concepto),create('small',dayName.format(new Date(item.fecha+'T12:00'))+' · '+detail));
      values.append(create('strong',money(item.total)));
      if (item.tipo==='compartido') values.append(create('small','Mi parte '+money(item.parte)));
      row.append(icon,info,values,create('span','›','movementNext'));
      row.onclick=()=>edit(item);
      root.append(row);
    }
    if (!root.childElementCount) {
      const empty=create('div',null,'emptyLedger');
      empty.append(create('strong',filter==='todos'?'Sin movimientos este mes':'Sin movimientos en este filtro'));
      if (filter==='adelanto') empty.append(create('p','Anota lo que pagaste por ella. Cuando te devuelva dinero, usa Registrar abono.'));
      else if (!data.movimientos.length) empty.append(create('p','Toca Nuevo gasto o dile a Jarvis «Anota un gasto compartido de 600 en cena».'));
      root.append(empty);
    }
  }
  function showLedger() {
    form.hidden=true;
    ledger.hidden=false;
    note.textContent='';
    panel.scrollTop=0;
    el('expenseHeading').textContent='Gastos';
    el('netBalance').textContent=money(Math.abs(data.saldo));
    el('netLabel').textContent=data.saldo>0?'Ella te debe':data.saldo<0?'Le debes a ella':'Están a mano';
    el('netLabel').dataset.sign=Math.sign(data.saldo);
    el('mySpent').textContent=money(data.mi_gasto);
    el('bothSpent').textContent=money(data.compartido);
    el('advancedTotal').textContent=money(data.adelantado);
    el('monthLabel').textContent=title(monthName.format(new Date(data.mes+'-01T12:00')));
    el('monthForward').disabled=data.mes>=data.hoy.slice(0,7);
    el('monthBack').disabled=data.mes==='1000-01';
    list();
  }
  async function load(month='',draft=null,success='') {
    const request=++seq;
    note.textContent='Consultando gastos…';
    ledger.hidden=form.hidden=el('expenseRetry').hidden=true;
    try {
      const result = await api('/gastos'+(month?'?mes='+month:''));
      if (!name || !panel.open || seq!==request) return;
      data=result;
      el('expenseCategory').replaceChildren(...data.categorias.map(c=>new Option(c,c)));
      showLedger();
      note.textContent=success;
      if (draft?.vista==='nuevo') edit(draft);
    } catch(e) {
      if (!name || !panel.open || seq!==request) return;
      note.textContent=success+' '+e.message;
      el('expenseRetry').hidden=false;
      el('expenseRetry').onclick=()=>load(month,draft);
    }
  }
  function changeMonth(delta) {
    const d=new Date(data.mes+'-01T12:00');
    d.setMonth(d.getMonth()+delta);
    load(d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0'));
  }
  el('monthBack').onclick=()=>changeMonth(-1);
  el('monthForward').onclick=()=>changeMonth(1);
  el('reloadLedger').onclick=()=>load(data.mes);
  function kind() {
    return entry.tipo==='abono'?'abono':choice('expenseTypes');
  }
  function preview() {
    const type=kind(), shared=type==='compartido', transfer=type==='abono';
    const mine=choice('expenseWho')==='yo', automatic=choice('expenseMode')==='mitad';
    el('expenseTypes').hidden=transfer;
    el('expensePayer').hidden=!shared && !transfer;
    el('advanceHint').hidden=type!=='adelanto';
    el('expenseSplit').hidden=!shared;
    el('expenseCategoryLabel').hidden=transfer;
    el('partialLabel').hidden=automatic;
    el('payerLabel').textContent=transfer?'¿Quién devolvió dinero?':'¿Quién pagó?';
    el('expenseTotalLabel').textContent=transfer?'Importe del abono':'Importe total';
    const total=parse(amount.value);
    const part=automatic && total ? Math.floor((total+Number(mine))/2) : parse(partial.value);
    const valid=total>0 && (!shared || (part!==null && part<=total));
    el('mySplit').textContent=valid?money(part):'—';
    el('herSplit').textContent=valid?money(total-part):'—';
    const effect=el('expenseEffect');
    if (!valid) {
      effect.textContent=!total?'Usa pesos y hasta dos decimales, sin separador de miles.':'Mi parte debe estar entre cero y el total.';
      return;
    }
    const delta=type==='adelanto'?total:shared?(mine?total-part:-part):transfer?(mine?total:-total):0;
    const net=data.saldo-(entry.saldo||0)+delta;
    effect.textContent=type==='personal' && !entry.saldo?'Solo se suma a tus gastos.':
      net===0?'Con este movimiento quedan a mano.':
      (net>0?'Después, ella te deberá ':'Después, le deberás ')+money(Math.abs(net))+'.';
    if (type==='adelanto') effect.textContent+=' Tu gasto del mes no aumenta.';
    if (transfer) effect.textContent+=' El abono solo registra un pago ya hecho.';
  }
  function edit(item={}) {
    entry={...item,id:item.id||crypto.randomUUID(),version:item.version||0};
    const transfer=item.tipo==='abono';
    ledger.hidden=true;
    form.hidden=false;
    note.textContent='';
    form.reset();
    panel.scrollTop=0;
    el('expenseHeading').textContent=item.id?'Editar movimiento':transfer?'Registrar abono':'Nuevo gasto';
    el('expenseSave').textContent=item.id?'Guardar cambios':transfer?'Guardar abono':'Guardar gasto';
    el('expenseDelete').hidden=!item.id;
    choice('expenseTypes',transfer?'personal':item.tipo||'personal');
    choice('expenseWho',item.pago||(transfer && data.saldo>0?'ella':'yo'));
    choice('expenseMode',item.mi_parte==null?'mitad':'libre');
    const total=item.total||(transfer && Math.abs(data.saldo)<=999999999?Math.abs(data.saldo):0);
    amount.value=total?(total/100).toFixed(2):'';
    partial.value=item.mi_parte==null?'':(item.mi_parte/100).toFixed(2);
    el('expenseName').value=item.concepto||(transfer?'Abono':'');
    el('expenseCategory').value=item.categoria||'Otros';
    el('expenseDate').max=data.hoy;
    el('expenseDate').value=item.fecha||data.hoy;
    preview();
  }
  el('myAdvances').onclick=()=>{
    choice('expenseFilters',choice('expenseFilters')==='adelanto'?'todos':'adelanto');
    list();
  };
  el('addExpense').onclick=()=>edit(choice('expenseFilters')==='adelanto'?{tipo:'adelanto'}:{});
  el('addTransfer').onclick=()=>edit({tipo:'abono'});
  el('expenseCancel').onclick=showLedger;
  amount.oninput=partial.oninput=preview;
  function busy(flag) {
    saving=flag;
    for (const input of form.elements) input.disabled=flag;
  }
  async function save(payload) {
    if (saving) return;
    const request=++seq;
    busy(true);
    note.textContent='';
    try {
      await api('/gastos/'+entry.id+(payload?'':'?version='+entry.version),payload?'PUT':'DELETE',payload);
      if (!name || !panel.open || seq!==request) return;
      busy(false);
      choice('expenseFilters',payload?.tipo==='adelanto' && choice('expenseFilters')==='adelanto'?'adelanto':'todos');
      await load(payload?payload.fecha.slice(0,7):data.mes,null,payload?'Movimiento guardado.':'Movimiento eliminado.');
    } catch(e) {
      if (!name || !panel.open || seq!==request) return;
      busy(false);
      note.textContent=e.message;
      panel.scrollTop=0;
    }
  }
  form.onsubmit=event=>{
    event.preventDefault();
    const tipo=kind(), total=parse(amount.value), concepto=el('expenseName').value.trim();
    const custom=tipo==='compartido' && choice('expenseMode')==='libre';
    const mi_parte=custom?parse(partial.value):null;
    if (!total) { amount.focus(); return; }
    if (!concepto) { el('expenseName').value=''; el('expenseName').reportValidity(); return; }
    if (custom && (mi_parte===null || mi_parte>total)) return partial.focus();
    save({version:entry.version,tipo,total,concepto,mi_parte,fecha:el('expenseDate').value,
      pago:['personal','adelanto'].includes(tipo)?'yo':choice('expenseWho'),categoria:el('expenseCategory').value});
  };
  el('expenseDelete').onclick=()=>{
    if (entry.version && confirm('¿Eliminar «'+entry.concepto+'» por '+money(entry.total)+' y recalcular el saldo?')) save(null);
  };
  function clear() {
    seq++;
    data=entry=null;
    busy(false);
    form.reset();
    form.hidden=ledger.hidden=el('expenseRetry').hidden=true;
    el('expenseRetry').onclick=null;
    el('movements').replaceChildren();
    el('expenseCategory').replaceChildren();
    el('monthLabel').textContent='';
    for (const id of ['netBalance','netLabel','mySpent','bothSpent','advancedTotal','expenseNote','mySplit','herSplit','expenseEffect']) el(id).textContent='';
    el('expenseHeading').textContent='Gastos';
    if (panel.open) panel.close();
  }
  function open(draft) {
    if (!name || panel.open) return;
    stopMicrophones();
    Access.stop();
    choice('expenseFilters',draft?.filtro==='adelanto'?'adelanto':'todos');
    panel.showModal();
    load('',draft);
  }
  function start() {
    if (name && location.hash==='#gastos') {
      history.replaceState(null,'',location.pathname);
      open();
    }
  }
  el('openExpenses').onclick=()=>open();
  el('expenseClose').onclick=()=>panel.close();
  panel.onclose=()=>{ if (!panel.open) clear(); };
  window.addEventListener('hashchange',start);
  return {open,clear,start};
})();
