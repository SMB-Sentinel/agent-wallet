'use strict';
const el = id => document.getElementById(id);
const usd = cents => '$'+(cents/100).toFixed(2);
const labels = {
  'over-the-cap':'Over $60', 'not-on-the-list':'Outsider', 'already-paid':'Duplicate',
  'over-budget':'Over budget', currency:'Currency', suspended:'Suspended'
};
const reasons = {
  'over-the-cap':'Over the $60 cap', 'not-on-the-list':'Unlisted payee',
  'already-paid':'Invoice already paid', 'over-budget':'Over budget',
  currency:'USD only', suspended:'Supplier paused', 'nothing-to-pay':'Amount must be positive',
  'ledger-full':'Ledger full'
};
let state, busy=false, retry=null;
function node(tag, text, cls=''){
  const n=document.createElement(tag);
  n.textContent=text; n.className=cls;
  return n;
}
function button(text,action,cls=''){
  const n=node('button',text,cls);
  n.type='button'; n.onclick=action;
  return n;
}
function tell(text){
  el('tip').classList.toggle('complete',text.startsWith('6/6'));
  el('tip').hidden=!text;
  el('tip').textContent=text;
}
function fresh(){
  el('invoice').value='INV-'+String(state.events.length+1).padStart(3,'0');
}
function prepare(key){
  const active=[1,2,3].find(v=>!state.paused.includes(v));
  const last=state.payments.at(-1);
  let vendor=active||1, cents=1000, hint='', currency='USD';
  fresh();
  if(key==='over-the-cap') cents=6001;
  if(key==='not-on-the-list') vendor=0;
  if(key==='currency') currency='EUR';
  if(key==='suspended'){
    vendor=state.paused[0]||1;
    if(!state.paused.length) hint='Pause Green Acre under Supplier controls, then send this invoice.';
  }
  if(key==='already-paid'){
    if(last){el('invoice').value=last.invoice; cents=last.cents}
    else hint='Send this first payment, then send the same invoice ID again.';
  }
  if(key==='over-budget'){
    cents=Math.min(state.left+1,6000);
    if(state.left>=6000) hint='Send this payment first. Pick Over budget again to try one cent above the new balance.';
  }
  if(!active && !['suspended','currency','not-on-the-list'].includes(key))
    hint='Resume a supplier under Supplier controls first.';
  el('vendor').value=vendor;
  el('amount').value=(cents/100).toFixed(2);
  el('currency').value=currency;
  el('pending').checked=false;
  tell(hint||'Invoice ready. Send it to see the result.');
  if(innerWidth<730) el('payment').scrollIntoView({block:'center'});
}
function drawTrail(e){
  const target=el('trail');
  target.replaceChildren();
  const row=(name,value,cls='')=>{
    const r=node('div','','row');
    r.append(node('span',name),node('b',value,cls));target.append(r);
  };
  const sent=!!e, gate=!!e?.line, allowed=sent && e.status!=='blocked';
  row('01   Simulated agent',sent?'Forwarded':'Ready');
  row('02   Wallet checks',!sent?'Waiting':gate?'Passed':reasons[e.reason],sent?(gate?'ok':'warn'):'');
  row('03   Rattle gate',!gate?'Not called':allowed?'Approved':reasons[e.reason]||e.reason,gate?(allowed?'ok':'warn'):'');
  const current=state.payments.find(p=>p.id===e?.id);
  row('04   Mock payment',current?current.status+' · '+usd(current.cents-current.refunded):sent?'No charge':'Waiting',allowed?'ok':'');
  if(sent) target.append(node('p',e.invoice+' · '+state.vendors[e.vendor]+' · '+(e.cents/100).toFixed(2)+' '+e.currency));
  el('evidence').hidden=!gate;
  el('wire').textContent=gate?'→ '+e.line+'\n← '+e.answer:'';
}
function historyRow(e){
  const row=node('div','','entry');
  const charge=state.payments.find(p=>p.id===e.id);
  if(e.op==='pay'){
    row.append(node('strong',e.invoice+' · '+state.vendors[e.vendor]),
      node('b',e.currency==='USD'?usd(e.cents):(e.cents/100).toFixed(2)+' '+e.currency),
      node('span','#'+e.id+(charge?.refunded?' · Refunded '+usd(charge.refunded):'')),
      node('b',charge?charge.status:reasons[e.reason]||e.reason,charge?'ok':'warn'));
    if(e.line){
      const d=node('details','');
      d.append(node('summary','Gate transcript'),node('pre','→ '+e.line+'\n← '+e.answer));row.append(d);
    }
    const actions=node('div','','actions');
    if(charge?.status==='pending'){
      for(const op of ['settled','failed']) actions.append(button(op==='settled'?'Settle':'Mark failed',()=>act({op,ref:e.id})));
    }else if(charge?.status==='settled' && charge.refunded<e.cents){
      actions.append(button('Refund',()=>confirmAction(charge)));
    }
    if(actions.childNodes.length) row.append(actions);
  }else{
    row.append(node('span','#'+e.id+' · '+(e.op==='vendor'?state.vendors[e.vendor]: 'Payment #'+e.ref)),
      node('b',e.op==='vendor'?(e.pause?'Paused':'Resumed'):e.op==='refund'?'Refunded '+usd(e.cents):e.op));
  }
  return row;
}
function draw(){
  for(const [id,key] of Object.entries({left:'left',held:'pending',credited:'refunds',net:'net'}))
    el(id).textContent=usd(state[key]);
  el('bar').value=state.left;
  el('build').textContent='BIN/GATE · '+state.build.slice(0,8);
  el('score').textContent=state.goals.length+' / 6';
  if(!el('vendor').options.length){
    for(const v of [1,2,3,0]) el('vendor').add(new Option(state.vendors[v],v));
  }
  el('presets').replaceChildren(...Object.keys(labels).map((key,i)=>{
    const done=state.goals.includes(key);
    const b=button(labels[key],()=>prepare(key),done?'done':'');
    b.prepend(node('b',done?'✓':'0'+(i+1)));
    return b;
  }));
  el('vendors').replaceChildren(...[1,2,3].map(v=>{
    const paused=state.paused.includes(v);
    return button((paused?'Resume ':'Pause ')+['','Green Acre','Bayline','Palm Linen'][v],
      ()=>act({op:'vendor',vendor:v,pause:!paused}),paused?'warn':'');
  }));
  el('count').textContent=' · '+state.events.length;
  el('history').replaceChildren(...state.events.slice().reverse().map(historyRow));
  if(!state.events.length) el('history').append(node('span','No activity yet. Send your first invoice above.'));
  drawTrail(state.events.findLast(e=>e.op==='pay'));
  if(state.goals.length===6) tell('6/6 · Round complete! You triggered every safeguard. Export the round or start again.');
  else if(state.result?.op==='pay' && !state.result.reason && !state.goals.includes('already-paid'))
    tell('Payment approved. Send that invoice again to test duplicate detection.');
}
async function act(data){
  if(busy) return;
  busy=true;
  el('error').hidden=true;
  document.querySelectorAll('button').forEach(b=>b.disabled=true);
  try{
    let result;
    if(window.localRound){
      result=await window.localRound(data);
    }else{
    let options={cache:'no-store'};
    if(data){
      const key=JSON.stringify(data);
      if(retry?.key!==key) retry={key,token:Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')};
      options={...options,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,token:retry.token})};
    }
    const r=await fetch(data?'/action':'/state',options);
    result=await r.json();
    if(!r.ok) throw Error(result.error||'Wallet unavailable');
    }
    retry=null;state=result;
    tell('');
    if(!data||data.op==='reset') fresh();
    if(data?.op==='reset') el('payment').reset();
    draw();
    if(data?.op==='pay' && state.goals.length===6) el('tip').scrollIntoView({block:'center'});
    else if(data?.op==='pay' && innerWidth<730) el('trail').scrollIntoView({block:'center'});
  }catch(error){
    el('error').textContent=error.message+' · Reload to check the ledger.';
    el('error').hidden=false;
    el('error').scrollIntoView({block:'center'});
  }finally{
    busy=false;
    document.querySelectorAll('button').forEach(b=>b.disabled=!state && b.id!=='reset' && !b.closest('dialog'));
  }
}
function confirmAction(charge){
  const modal=el('modal');
  el('question').textContent=charge?'Refund '+charge.invoice+'?':'Start a new round?';
  el('explain').textContent=charge?'Return up to '+usd(charge.cents-charge.refunded)+'. The approval budget stays unchanged.':'Your current wallet and score will be left behind. Export the round first if you want a copy.';
  el('creditLabel').hidden=!charge;
  el('refund').value=charge?((charge.cents-charge.refunded)/100).toFixed(2):'';
  el('confirm').onsubmit=e=>{
    e.preventDefault();modal.close();
    act(charge?{op:'refund',ref:charge.id,amount:el('refund').value}:{op:'reset'});
  };
  modal.showModal();
}
el('back').onclick=()=>el('modal').close();
el('reset').onclick=()=>confirmAction(null);
el('clear').onclick=()=>{fresh();el('invoice').select()};
el('payment').onsubmit=e=>{
  e.preventDefault();
  act({op:'pay',vendor:Number(el('vendor').value),invoice:el('invoice').value,
    amount:el('amount').value,currency:el('currency').value,pending:el('pending').checked});
};
el('download').onclick=()=>{
  const a=node('a','');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}));
  a.download='wallet-round.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
act();
