// Public, single-player edition. No wallet backend. Only the Rattle program can approve.
(() => {
  const hash = 'e2a2d23da80609198e2581f81154fe2bb21f8e3a4fd59345929b489073100af6';
  const vendors = {0:'Unknown supplier',1:'Green Acre Produce',2:'Bayline Seafood',3:'Palm Linen Service'};
  const storageKey='smb-sentinel-round-v2';
  const worker = new Worker('./worker.js');
  let seq=0;
  function run(lines){
    const id=++seq;
    return new Promise((resolve,reject)=>{
      const fail=()=>reject(Error('Gate unavailable. Reload to retry.'));
      const timer=setTimeout(fail,15000);
      worker.onerror=fail;
      worker.onmessage=({data})=>{
        if(data.id!==id)return;
        clearTimeout(timer);
        if(data.error)fail(); else resolve(data.value);
      };
      worker.postMessage({id,lines});
    });
  }
  const ready=run(null).then(m=>m.real && m.sum===hash).catch(()=>false);
  function check(ok,msg='Wallet data inconsistent. Start a new round.'){
    if(!ok)throw Error(msg);
  }
  function amount(s){
    check(/^[0-9]{1,7}(?:\.[0-9]{1,2})?$/.test(s),'Use a positive amount with up to two decimal places.');
    const [whole,part='']=s.split('.');
    return Number(whole)*100+Number(part.padEnd(2,'0'));
  }
  async function number(name){
    check(/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,47}$/.test(name) && name===name.trim(),'Enter a short invoice ID with letters or digits.');
    if(/^\d+$/.test(name) && BigInt(name)<=18446744073709551599n) return String(BigInt(name));
    const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(name));
    return String((new DataView(bytes).getBigUint64(0)>>8n)+(1n<<56n));
  }
  function project(events){
    const charges=new Map(), paused=new Set(), goals=new Set();
    let gross=0, pending=0, refunds=0, net=0;
    for (const e of events){
      if(e.op==='vendor'){
        if(e.pause)paused.add(e.vendor);else paused.delete(e.vendor);
      }else if(e.op==='pay'){
        if(['currency','suspended','over-the-cap','not-on-the-list','over-budget','already-paid'].includes(e.reason)) goals.add(e.reason);
        if(e.status!=='blocked') charges.set(e.id,{...e,refunded:0});
      }else if(e.op==='refund') charges.get(e.ref).refunded+=e.cents;
      else charges.get(e.ref).status=e.op;
    }
    const payments=[...charges.values()];
    for(const p of payments){
      gross+=p.cents;
      refunds+=p.refunded;
      if(p.status==='pending')pending+=p.cents;
      if(p.status==='settled')net+=p.cents-p.refunded;
    }
    return {payments,events,paused:[...paused],goals:[...goals],gross,left:10000-gross,pending,net,refunds,vendors,build:hash};
  }
  async function decide(s,a){
    const {op,vendor,invoice,currency,ref}=a;
    const event={op,id:s.events.length+1};
    if(op==='vendor'){
      check([1,2,3].includes(vendor));
      return {...event,vendor,pause:a.pause};
    }
    if(op!=='pay'){
      const p=s.payments.find(item=>item.id===ref);
      if(op==='refund'){
        const cents=amount(a.amount);
        check(p?.status==='settled' && cents>0 && cents<=p.cents-p.refunded,'Refund must fit the remaining settled amount.');
        return {...event,ref,cents};
      }
      check(['settled','failed'].includes(op) && p?.status==='pending');
      return {...event,ref};
    }
    const cents=amount(a.amount), n=await number(invoice);
    check([0,1,2,3].includes(vendor));
    const e={...event,invoice,vendor,cents,number:n,currency,status:'blocked',line:null,answer:null};
    if(currency!=='USD')return {...e,reason:'currency'};
    if(s.paused.includes(vendor))return {...e,reason:'suspended'};
    e.line=['pay',vendor,cents,n].join(' ');
    const history=s.payments.map(p=>p.line);
    check(history.every(line=>/^pay [123] [0-9]+ [0-9]+$/.test(line)));
    const {out}=await run([...history,e.line,''].join('\n'));
    check(out.length===history.length+1 && s.payments.every((p,i)=>out[i]===p.answer && out[i].startsWith('yes ')));
    e.answer=out.at(-1);
    const allowed=e.answer.startsWith('yes ');
    const spent=s.gross+(allowed?cents:0);
    e.reason=allowed?'':e.answer.split(' ')[1];
    const expected=[allowed?'yes':'no '+e.reason,vendor,cents,n,'spent',spent,'left',10000-spent].join(' ');
    check(e.answer===expected && spent<=10000 && (!allowed || (vendor>0 && cents>0 && cents<=6000)),'Unexpected gate result. No mock charge recorded.');
    if(allowed)e.status=a.pending?'pending':'settled';
    return e;
  }
  window.localRound=async a=>{
    check(await ready,'Could not verify the Rattle gate. Reload to retry.');
    if(a?.op==='reset')sessionStorage.removeItem(storageKey);
    const events=JSON.parse(sessionStorage.getItem(storageKey)||'[]');
    const s=project(events);
    if(!a||a.op==='reset')return s;
    check(events.length<500,'Start a new round after 500 actions.');
    const result=await decide(s,a);
    events.push(result);
    const next=project(events);
    sessionStorage.setItem(storageKey,JSON.stringify(events));
    return {...next,result};
  };
})();
