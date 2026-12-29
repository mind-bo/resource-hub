'use strict';
/* Shared drawings and things to try. Chapters register themselves in CH. */
const CH={};

const $=s=>document.getElementById(s),V=n=>`var(--${n})`,calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
const hm=m=>{const h=Math.floor(m/60),x=m%60;return (h>12?h-12:h)+(x?':'+String(x).padStart(2,'0'):'')+(h>11?' PM':' AM')};
const sized=(svg,f)=>{let w0=0;const go=()=>{const w=svg.clientWidth;if(w&&w!==w0){w0=w;f(w)}};new ResizeObserver(go).observe(svg);go()};
/* hand-drawn helpers: a line that is not quite straight, drawn twice */
let sd=7;const rnd=()=>(sd=(sd*16807)%2147483647)/2147483647,j=a=>(rnd()-.5)*a;
const ln=(x1,y1,x2,y2,c='ink',w=2.4,e='')=>{let o='';for(let k=0;k<2;k++)o+=`M${x1+j(2)} ${y1+j(2)}Q${(x1+x2)/2+j(4)} ${(y1+y2)/2+j(4)} ${x2+j(2)} ${y2+j(2)}`;return `<path d="${o}" fill="none" stroke="${V(c)}" stroke-width="${w*.7}" stroke-linecap="round" ${e}/>`};
const box=(x,y,w,h,c='ink',f='bg',e='')=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9" fill="${V(f)}"/>`+ln(x+6,y,x+w-6,y,c,2.4,e)+ln(x+w,y+6,x+w,y+h-6,c,2.4,e)+ln(x+w-6,y+h,x+6,y+h,c,2.4,e)+ln(x,y+h-6,x,y+6,c,2.4,e);
const tx=(x,y,t,s=15,c='ink',a='start',w=600)=>`<text x="${x}" y="${y}" font-size="${s}" text-anchor="${a}" font-weight="${w}" style="fill:${V(c)}">${t}</text>`;
const head=(who,mood='smile')=>{const c=who,h={ben:`<path d="M-19-4C-22-24-6-28 2-26 16-27 22-14 19-3 14-9 13-14 8-15-2-9-12-13-19-4Z" fill="light-dark(#4a3423,#a9805c)"/>`,cal:`<path d="M-17-9C-12-24 12-25 17-9 8-15-8-15-17-9Z" fill="${V('cal')}"/><circle cx="-7" cy="-2" r="6" fill="none" stroke="${V('ink')}" stroke-width="2"/><circle cx="8" cy="-2" r="6" fill="none" stroke="${V('ink')}" stroke-width="2"/><path d="M-1-2h3" stroke="${V('ink')}" stroke-width="2"/>`,ana:`<circle cx="3" cy="-26" r="8" fill="${V('ana')}"/><path d="M-19 0C-22-24 21-26 19 0 15-10 4-14-4-13-12-12-16-8-19 0Z" fill="${V('ana')}"/>`}[who];
return `<circle r="19" fill="${V(c+'bg')}" stroke="${V('ink')}" stroke-width="2.4"/>${h}<circle cx="-7" cy="-1" r="2" fill="${V('ink')}"/><circle cx="8" cy="-1" r="2" fill="${V('ink')}"/><path d="${mood=='smile'?'M-6 8Q1 14 8 8':mood=='oh'?'M-2 9a3 3 0 1 0 6 0a3 3 0 1 0-6 0':'M-6 11Q1 6 8 11'}" fill="none" stroke="${V('ink')}" stroke-width="2.2" stroke-linecap="round"/>`};
const drill=(s=1)=>`<g transform="scale(${s})" stroke="${V('ink')}" stroke-width="${2.6/s}" stroke-linejoin="round"><path d="M-104-14h34v5h-34l-8-2.5z" fill="${V('line')}"/><path d="M-72-23h18l4 4v16l-4 4h-18z" fill="${V('soft')}"/><path d="M-50-30H34Q50-30 50-14V2Q50 12 38 12H-50Z" fill="light-dark(#e2572b,#e2673d)"/><path d="M4 12h30l12 52H12Z" fill="light-dark(#3a3a3a,#5a5a5a)"/><path d="M-2 62h58q5 0 5 6v18q0 5-5 5H-2q-5 0-5-5V68q0-6 5-6Z" fill="light-dark(#e2572b,#e2673d)"/><path d="M3 16q-10 6-4 18l8 1" fill="${V('soft')}"/><path d="M-36-20H28M-36-12H10" fill="none" stroke="light-dark(#8f2d10,#7c2a10)"/></g>`;
/* calendar */
const D0=540,D1=1140,pc=m=>(m-D0)/(D1-D0)*100+'%',wd=m=>m/(D1-D0)*100+'%';
const bk=(cls,s,e,t)=>`<div class="bk ${cls}" style="left:${pc(s)};width:${wd(e-s+30)}"><b>${t}</b><s style="width:${30/(e-s+30)*100}%"></s></div>`;
const grid=()=>[540,720,840,1020,1110].map(m=>`<i style="left:${pc(m)}"><span>${hm(m).replace(':30 PM',':30')}</span></i>`).join('');
const free=s=>s+90<=840||s>=1050;
const us=v=>{const g=Math.pow(10,v/100*4);return g},ut=g=>g<1000?`${g<10?g.toFixed(g<9.95&&g%1>.05?1:0):Math.round(g)} µs`:`${(g/1000).toFixed(g<9950?1:0)} ms`.replace('.0','');
const key=(x,y,c='key')=>{const p=`<circle cx="${x}" cy="${y}" r="8"/><path d="M${x} ${y+8}v26m0-3h8m-8-8h6"/>`;return `<g fill="none" stroke="${V('ink')}" stroke-width="7">${p}</g><g fill="none" stroke="${V(c)}" stroke-width="3.4">${p}</g>`};
/* the scheduler game. A program is a list of steps; do() may return false to say "asleep" */
const game=(el,o)=>{let S,pos,log,found={},tries=0,broke=0,sleep;
const reset=()=>{S=o.init();pos=[0,0];log=[];sleep=[0,0]};
const step=(i,quiet)=>{const st=o.progs[i][pos[i]];if(!st)return;if(st.can&&!st.can(S)){sleep[i]=1;return}sleep[i]=0;log.push([i,typeof st.s=='function'?st.s(S,i):st.s]);st.do&&st.do(S,i);pos[i]++;if([0,1].every(k=>pos[k]>=o.progs[k].length)){tries++;if(o.bad(S))broke++;if(o.orders){const k=log.map(l=>'BC'[l[0]]).join('');found[k]=o.bad(S)}}};
const stuck=()=>[0,1].every(k=>pos[k]<o.progs[k].length&&o.progs[k][pos[k]].can&&!o.progs[k][pos[k]].can(S));
el.innerHTML=`<p class="t">${o.title}</p>${o.show?'<div class="shw"></div>':'<svg class="scn" aria-hidden="true"></svg>'}<div class="two ${o.cls||''}">${[0,1].map(i=>`<div><h4>${o.head?o.head[i]:o.names[i]+"'s thread"}</h4><ol class="st"></ol><button class="${o.btn[i]}">Next step</button></div>`).join('')}</div><div class="tl"></div><p class="say" aria-live="polite"></p>${o.orders?'<div class="six"></div>':''}<div class="row"><button class="re">Start over</button>${o.many?'<button class="mn">Try 1,000 random orders</button>':''}</div>${o.cap?`<figcaption>${o.cap}</figcaption>`:''}`;
const q=s=>el.querySelector(s),qa=s=>[...el.querySelectorAll(s)],L=o.names.map((n,i)=>o.let?o.let[i]:n[0]);let many='';
let sw=0;const scene=dl=>{if(o.show){q('.shw').innerHTML=o.show(S);return}const w=sw,m=w/2,g=q('.scn');if(!w)return;sd=5;g.setAttribute('viewBox',`0 0 ${w} 118`);let t='';
[0,1].forEach(i=>{const x=i?w-34:34,z=sleep[i]||dl,c=o.names[i].toLowerCase();t+=`<g transform="translate(${x} 46) scale(1.35)">${head(c,z?'sad':'smile')}</g>`;if(z)t+=tx(x+(i?-30:30),24,'z z',17,'soft',i?'end':'start')});
const at=(k,hx,hy,lab)=>{const h=S[k];t+=`<path d="M${hx} ${hy-14}v9q0 7 7 5" fill="none" stroke="${V('ink')}" stroke-width="3" stroke-linecap="round"/>`+(lab?tx(hx,hy-22,lab,15,'ink','middle'):'');t+=h==null?key(hx+2,hy+6):key(h?w-(k=='tent'?78:100):(k=='tent'?100:78),62)};
if(o.keys){at('drill',m-34,42,'drill');at('tent',m+34,42,'tent')}else{const lk='k' in S,cx=lk?m+(w<420?16:24):m,cw=w<420?96:130;t+=box(cx-cw/2,8,cw,100,'ink','bg')+tx(cx,30,'Sat, 2 to 5',14,'soft','middle')+(S.book.length?S.book.map((b,i)=>tx(cx,57+i*28,b,19,S.book.length>1?'bad':'good','middle',700)).join(''):tx(cx,62,'free',17,'soft','middle',400));if(lk)at('k',cx-cw/2-24,38)}
g.innerHTML=t};
const draw=()=>{const over=pos.every((p,k)=>p>=o.progs[k].length),dl=stuck();
qa('.st').forEach((u,i)=>u.innerHTML=o.progs[i].map((s,k)=>`<li class="${k<pos[i]?'did':k==pos[i]?((sleep[i]||dl)?'zz':'now'):''}">${k<pos[i]?'✓ ':''}${s.n}${k==pos[i]&&(sleep[i]||dl)?' (asleep)':''}</li>`).join(''));
scene(dl);qa('.two button').forEach((b,i)=>b.disabled=pos[i]>=o.progs[i].length||dl);
q('.tl').innerHTML=log.length?log.map(([i,t])=>`<span class="${L[i]}">${t}</span>`).join(''):'<i class="soft">Nothing has happened yet. Pick a side.</i>';
const r=many||(dl?['Stuck. '+o.stuck,'bad']:over?o.end(S):sleep[0]||sleep[1]?[o.wait(sleep[0]?0:1),'soft']:log.length?['Whose step is next?','soft']:['','']);q('.say').className='say '+r[1];q('.say').textContent=r[0];many='';
if(o.orders)q('.six').innerHTML=['BBCC','CCBB','BCBC','BCCB','CBBC','CBCB'].map(k=>k in found?`<div class="${found[k]?'r':'g'}"><em>${[...k].map(c=>c=='B'?'Ben':'Cal').join(' ')}</em>${found[k]?'both confirmed':'one winner'}</div>`:'<div>an order you haven\'t found</div>').join('')};
qa('.two button').forEach((b,i)=>b.onclick=()=>{if(pos.every((p,k)=>p>=o.progs[k].length))reset();step(i);draw()});
q('.re').onclick=()=>{reset();draw()};
if(o.many)q('.mn').onclick=()=>{let n=0,b0=broke;for(;n<1000;n++){reset();for(let g=0;g<400&&pos.some((p,k)=>p<o.progs[k].length);g++)step(Math.random()<.5?0:1)}many=o.tally?o.tally(broke-b0):[`1,000 orders, ${broke-b0} double bookings.`,'good'];draw()};
reset();if(o.pre)o.pre.forEach(i=>step(i));if(!o.show)sized(q('.scn'),w=>{sw=w;draw()});draw()};
const nm2=['Ben','Cal'],chk={n:'Check: is it free?',s:(S)=>S.book.length?'sees: taken':'sees: free',do:(S,i)=>S.ok[i]=!S.book.length},chg={n:'If so, write it down',s:(S,i)=>nm2[i]+(S.ok[i]?' writes':' is refused'),do:(S,i)=>S.ok[i]&&S.book.push(nm2[i])};
const endB=S=>S.book.length>1?['Both are told "Confirmed". There is one drill.','bad']:[`${S.book[0]} has the drill. ${S.book[0]=='Ben'?'Cal':'Ben'} is told that it is taken.`,'good'];

/* ---- small pieces for the text ---- */
const ask=(who,t)=>`<div class="ask ${who=='ben'?'n':who=='ana'?'m':''}"><svg viewBox="0 0 64 64" aria-hidden="true"><g transform="translate(32 37) scale(1.2)">${head(who,'oh')}</g></svg><p>${t}</p></div>`;
const chips=a=>`<div class="chips">${a.map(x=>typeof x=='string'?`<span>${x}</span>`:`<span class="${x[1]}">${x[0]}</span>`).join('')}</div>`;
const cards=a=>`<div class="st2">${a.map(([h,t,c])=>`<div class="${c||''}"><b>${h}</b>${t||''}</div>`).join('')}</div>`;
const gantt=rows=>`<div class="gn">${rows.map(([l,b])=>b?`<span>${l}</span><div>${b.map(([s,n,k,t])=>k=='w'?`<span class="w" style="left:${s}%;width:${n}%"></span>`:`<span class="bar ${k}" style="left:${s}%;width:${n}%">${t||''}</span>`).join('')}</div>`:`<b style="grid-column:1/-1;font-weight:600;margin-top:6px">${l}</b>`).join('')}</div>`;
const keep=a=>`<div class="keep"><h3 style="margin-top:0">Remember</h3><ul>${a.map(x=>`<li>${x}</li>`).join('')}</ul></div>`;
const table=(h,rows)=>`<table><thead><tr>${h.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
const fig=(id,t,body='',cap='')=>`<figure${id?` id="${id}"`:''}>${t?`<p class="t">${t}</p>`:''}${body}${cap?`<figcaption>${cap}</figcaption>`:''}</figure>`;
/* measured bars: [label, value, shown text, colour] */
const bars=(rows,max)=>`<div class="bars">${rows.map(([l,v,t,c])=>`<div><strong>${t??v.toLocaleString('en')}</strong>${l}<u><b style="width:${Math.max(v?0.6:0,Math.min(100,v/max*100))}%;background:${V(c||'bad')}"></b></u></div>`).join('')}</div>`;
const lanes=a=>`<div class="lanes">${a.map(([t,s,x])=>`<div><p>${t}</p><div class="tl">${s.map(q=>`<span class="${q[0]}">${q.slice(2)}</span>`).join('')}</div><small>${x}</small></div>`).join('')}</div>`;
/* choose one of a few situations. o.opts: [button, html, sentence, class] */
const pick=(id,o)=>{const el=$(id);el.innerHTML=`${o.t?`<p class="t">${o.t}</p>`:''}<div class="row" role="group">${o.opts.map(x=>`<button aria-pressed="false">${x[0]}</button>`).join('')}</div><div class="out2"></div><p class="say" aria-live="polite"></p>${o.cap?`<figcaption>${o.cap}</figcaption>`:''}`;const B=[...el.querySelectorAll('button')],go=i=>{B.forEach((b,k)=>b.setAttribute('aria-pressed',k==i));const x=o.opts[i];el.querySelector('.out2').innerHTML=typeof x[1]=='function'?x[1]():x[1]||'';const s=el.querySelector('.say');s.className='say '+(x[3]||'');s.textContent=x[2]||''};B.forEach((b,i)=>b.onclick=()=>go(i));go(o.at||0)};
/* one slider. o.html(v) draws, o.say(v) gives [sentence, class] */
const slide=(id,o)=>{const el=$(id);el.innerHTML=`${o.t?`<p class="t">${o.t}</p>`:''}<div class="out2"></div><label for="${id}S"></label><input type="range" id="${id}S" min="${o.min}" max="${o.max}" step="${o.step||1}" value="${o.at}"><p class="say" aria-live="polite"></p>${o.cap?`<figcaption>${o.cap}</figcaption>`:''}`;const s=$(id+'S'),d=()=>{const v=+s.value,x=o.say(v);el.querySelector('label').textContent=o.label(v);el.querySelector('.out2').innerHTML=o.html(v);const p=el.querySelector('.say');p.className='say '+(x[1]||'');p.textContent=x[0]};s.oninput=d;d()};
/* a list of steps that you can stop at any point. o.steps: [colour letter, text]; o.end(k) after k steps: [html, sentence, class] */
const cut=(id,o)=>{const el=$(id),n=o.steps.length;let k=o.at??-1;const d=()=>{const x=k<0?null:o.end(k);el.innerHTML=`<p class="t">${o.t}</p><ol class="cutl">${o.steps.map(([c,t],i)=>`<li>${i>=(o.from??0)?`<button data-k="${i}" aria-pressed="${k==i}">${k==i?o.word||'the program dies here':o.hint||'stop it here'}</button>`:''}<div class="s ${c} ${k>=0&&i>=k?'off':''}">${t}</div></li>`).join('')}<li><button data-k="${n}" aria-pressed="${k==n}">${k==n?(o.last||'everything ran'):(o.lastHint||'let everything run')}</button></li></ol><div class="out2">${x?x[0]:''}</div><p class="say ${x?x[2]:'soft'}" aria-live="polite">${x?x[1]:o.ask||'Choose a place between two steps.'}</p>${o.cap?`<figcaption>${o.cap}</figcaption>`:''}`;el.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>{k=+b.dataset.k;d();el.querySelector(`[data-k="${k}"]`).focus({preventScroll:true})})};d()};
/* boxes with lines, and something that travels. nodes: {id:[x%,y,label,sub,colour,width]}; links: [a,b,colour,dash]; plays: [button, [ids], sentence, class, colour] */
const flow=(id,o)=>{const el=$(id);el.innerHTML=`<p class="t">${o.t}</p><svg role="img" aria-label="${o.alt||o.t}"></svg><div class="row">${o.plays.map(p=>`<button>${p[0]}</button>`).join('')}</div><p class="say" aria-live="polite">${o.first||''}</p>${o.cap?`<figcaption>${o.cap}</figcaption>`:''}`;const g=el.querySelector('svg');let P={},run=0,dot;
sized(g,w=>{g.setAttribute('viewBox',`0 0 ${w} ${o.h}`);g.style.height=o.h+'px';sd=17;P={};const sm=w<480;let a='',b='';for(const k in o.nodes){const [x,y,l,s,c,wd]=o.nodes[k],W=(wd||120)*(sm?.76:1),X=Math.min(Math.max(x/100*w,W/2+2),w-W/2-2);P[k]=[X,y];const who=['ben','cal','ana'].includes(l);b+=who?`<g transform="translate(${X} ${y})">${head(l)}</g>`+tx(X,y+37,l[0].toUpperCase()+l.slice(1),14,l,'middle'):box(X-W/2,y-26,W,52,c=='new'?'ink':c||'ink',c=='new'?'key':'bg')+`<text x="${X}" y="${y+(s?-3:5)}" font-size="${sm?14:15}" font-weight="600" text-anchor="middle" style="fill:${c=='new'?'#1b1b1b':V('ink')}">${l}</text>`+(s?`<text x="${X}" y="${y+15}" font-size="13" text-anchor="middle" style="fill:${c=='new'?'#1b1b1b':V('soft')}">${s}</text>`:'')}
for(const [m,n,c,d] of o.links)a+=ln(P[m][0],P[m][1],P[n][0],P[n][1],c||'soft',2,d?'stroke-dasharray="6 6"':'');g.innerHTML=a+b+`<circle r="9" fill="${V('key')}" stroke="${V('ink')}" stroke-width="2.4" opacity="0"/>`;dot=g.lastElementChild});
[...el.querySelectorAll('.row button')].forEach((b,i)=>b.onclick=()=>{const [,path,t,c]=o.plays[i],me=++run,s=el.querySelector('.say');s.className='say '+(c||'');s.textContent=t;const D=calm?0:650,t0=performance.now(),n=path.length-1;const f=now=>{if(me!=run||!dot.isConnected)return;const u=D?Math.max(0,Math.min(n,(now-t0)/D)):n,k=Math.min(n-1,Math.floor(u)),q=u-k,A=P[path[k]],B=P[path[k+1]];dot.setAttribute('opacity',1);dot.setAttribute('cx',A[0]+(B[0]-A[0])*q);dot.setAttribute('cy',A[1]+(B[1]-A[1])*q);if(u<n)requestAnimationFrame(f)};requestAnimationFrame(f)})};
/* ---- the frame every chapter shares ---- */
const ORD=['0','1','2','3','4','5','6','7','8','9','9.5','10','11','12','13','14','15','16','17','18','19','20'];
const STEPS=['The problem','Why it happens','The options','How it works','The test','The price'];
const step=(n,h)=>`<h2 id="s${n}"><small>${n} · ${STEPS[n-1]}</small>${h}</h2>`;
/* an everyday comparison, and the place where it stops being true */
const like=(t,intro,pairs,ends)=>`<section class="like"><h3>${t}</h3><p>${intro}</p><dl>${pairs.map(([a,b])=>`<div><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl><p><b>Where the comparison breaks down.</b> ${ends}</p></section>`;
/* o.rows: [name, what you gain, what you pay]; o.pick is the row that wins */
const options=o=>`<div class="opt" role="table" aria-label="${o.q}"><div role="row" class="hd"><span role="columnheader">Option</span><span role="columnheader">You gain</span><span role="columnheader">You pay</span></div>${o.rows.map(([n,g,p],i)=>`<div role="row" class="${[o.pick].flat().includes(i)?'win':''}"><b role="cell">${n}${[o.pick].flat().includes(i)?'<em>my choice</em>':''}</b><span role="cell"><i>You gain</i>${g}</span><span role="cell"><i>You pay</i>${p}</span></div>`).join('')}</div><p><b>Which one wins here.</b> ${o.why}</p>`;
/* The system diagram. Nodes: [id, column 0-3, row, width in columns, [[name, from, until]], what it does, [[part, from, until]]] */
const SYS=[
['people',1,0,2,[['People','0']],'Ana, Ben, Cal and everybody else.',[['one shared keyboard','0','3'],['a terminal each','3','4'],['browsers','4']]],
['door',1,1,2,[['Front door','10']],'Takes every request and passes it to a copy that is running.',[]],
['app',1,2,2,[['The program','0','9'],['The program, in copies','9']],'Knows the rules, and decides every request.',[['states of a loan','0','9'],['a calendar per item','1','9'],['who may do what','2','9'],['a lock per item','3','5'],['request tags','4','9'],['one lock','5','9'],['cache','6','9'],['copy a','9'],['copy b','9'],['copy c','10'],['limits and breakers','16']]],
['log',3,2,1,[['Log','8']],'One line for each finished request, so that a failure can be explained later.',[]],
['file',1,3,2,[['Database file','5','9'],['One file per copy','9','10']],'Keeps every booking on disk, so that it survives a crash.',[['indexes','7','9'],['file a','9','10'],['file b','9','10']]],
['db',1,3,2,[['Shared database','10','12'],['Main database','12','13']],'The one place that all copies ask. It holds the bookings and the row locks.',[]],
['cache',0,3,1,[['Shared cache','11']],'Remembers finished answers for a short time. It can be lost without harm.',[]],
['members',1,3,1,[['Members’ database','13']],'Who everybody is, and the few facts that belong to a person instead of an item.',[['places','18'],['leader’s lease','19']]],
['shards',2,3,1,[['Items, split','13']],'Each item lives in exactly one shard, together with its bookings.',[['shard 1','13'],['shard 2','13']]],
['replica',3,3,1,[['Replica','12','13']],'A second database that repeats every change of the main one. It answers searches.',[]],
['views',3,3,1,[['Views','17']],'Free times, worked out in advance and ready to be searched.',[]],
['workers',0,4,1,[['Workers','14']],'Take jobs from a list and do them later: emails, reminders, expired bookings.',[['worker 1','14'],['worker 2','14']]],
['replicas',1,4,1,[['Replicas','13']],'One copy of each shard, for searches.',[['replica 1','13'],['replica 2','13']]],
['ann',2,4,1,[['Announcer','15']],'Carries events from the shards to Kafka. One of them leads, the other waits.',[['a, leads','19'],['b, waits','19']]],
['mail',0,5,1,[['Mail server','14']],'Belongs to somebody else. It may be slow or away.',[]],
['notif',1,5,1,[['Notifier','15']],'Reads events and writes a notice for the people concerned.',[]],
['kafka',2,5,1,[['Kafka','15']],'An ordered list of everything that happened. Every reader keeps its own place in it.',[]],
['reader',3,4,1,[['History reader','15','17'],['Builder','17']],'Reads events and keeps lists up to date that are quick to read.',[['history','17'],['free times','17']]],
['flow',2,6,1,[['Workflow','18']],'Follows each loan for days, and wakes up when something is due.',[]]];
const LINKS=['people-door','people-app','door-app','app-log','app-file','app-db','app-cache','app-members','app-shards','app-views','app-replica','db-replica','shards-replicas','db-workers','shards-workers','workers-mail','shards-ann','ann-kafka','kafka-notif','kafka-reader','reader-views','kafka-flow'];
const sys=c=>`<figure class="sys" data-c="${c}"></figure>`;
const drawSys=(el,c,o={})=>{const at=ORD.indexOf(c),is=(f,u,i)=>ORD.indexOf(f)<=i&&(!u||ORD.indexOf(u)>i);let now=at;
el.innerHTML=(o.bare?'':`<p class="t">The system after Challenge ${c}</p><div class="row" role="group" aria-label="Show the system"><button aria-pressed="false"${at?'':' hidden'}>Before</button><button aria-pressed="true"${at?'':' hidden'}>After</button></div>`)+`<div class="plan"></div><p class="say" aria-live="polite"></p><figcaption></figcaption>`;
const plan=el.querySelector('.plan'),say=el.querySelector('.say'),B=[...el.querySelectorAll('.row button')];
const draw=()=>{const L=SYS.map(([id,x,y,w,names,what,parts])=>{const n=names.find(n=>is(n[1],n[2],now));return n&&{id,x,y,w,n:n[0],nw:n[1]==ORD[now]&&names[0]==n,what,parts:parts.filter(p=>is(p[1],p[2],now)).map(p=>[p[0],p[1]==ORD[now]])}}).filter(Boolean),any=L.some(n=>n.nw||n.parts.some(p=>p[1]));
const rows=[...new Set(L.map(n=>n.y))].sort();
plan.innerHTML='<svg aria-hidden="true"></svg>'+L.map(n=>`<button class="node${n.nw&&now==at&&at?' new':''}" data-n="${n.id}" style="grid-column:${n.x+1}/span ${n.w};grid-row:${rows.indexOf(n.y)+1}"><b>${n.n}</b>${n.parts.length?`<span>${n.parts.map(p=>`<i class="${p[1]&&now==at&&at?'new':''}">${p[0]}</i>`).join('')}</span>`:''}</button>`).join('');
el.querySelector('figcaption').textContent=(now==at&&at?(any?'Yellow is new in this chapter. ':'No new part in this chapter. '):'')+'Press a part to see what it does.';say.textContent='';
plan.querySelectorAll('.node').forEach(b=>b.onclick=()=>{const n=L.find(n=>n.id==b.dataset.n);plan.querySelectorAll('.node').forEach(x=>x.classList.toggle('on',x==b));say.textContent=n.n+': '+n.what});wires()};
const wires=()=>{const g=plan.querySelector('svg'),r=plan.getBoundingClientRect();if(!r.width)return;g.setAttribute('viewBox',`0 0 ${r.width} ${r.height}`);let t='';const P=id=>{const b=plan.querySelector(`[data-n="${id}"]`);if(!b)return;const q=b.getBoundingClientRect();return{l:q.left-r.left,r:q.right-r.left,t:q.top-r.top,b:q.bottom-r.top,x:(q.left+q.right)/2-r.left,y:(q.top+q.bottom)/2-r.top}};
LINKS.forEach(k=>{const[a,b]=k.split('-');if(k=='people-app'&&P('door'))return;const A=P(a),Z=P(b);if(!A||!Z)return;let d;if(Math.abs(A.t-Z.t)<8){const f=A.x<Z.x;d=`M${f?A.r:A.l} ${A.y}L${f?Z.l:Z.r} ${f?A.y:Z.y}`}else{const dn=A.b<=Z.t,y1=dn?A.b:A.t,y2=dn?Z.t:Z.b,wide=A.r-A.l>r.width*.4,x1=wide?Math.max(A.l+16,Math.min(A.r-16,Z.x)):A.x,x2=Z.x;const s=dn?26:-26;d=`M${x1} ${y1}C${x1} ${y1+s} ${x2} ${y2-s} ${x2} ${y2}`}t+=`<path d="${d}"/>`});g.innerHTML=t};
B.forEach((b,i)=>b.onclick=()=>{now=i?at:at-1;B.forEach((x,k)=>x.setAttribute('aria-pressed',k==i));draw()});
new ResizeObserver(wires).observe(plan);draw()};
/* ---- opening pictures ---- */
const cyl=(x,y,w,h,f='bg',t='')=>`<g stroke="${V('ink')}" stroke-width="2.6"><path d="M${x-w/2} ${y-h/2}v${h}a${w/2} 12 0 0 0 ${w} 0v${-h}" fill="${V(f)}"/><ellipse cx="${x}" cy="${y-h/2}" rx="${w/2}" ry="12" fill="${V(f)}"/></g>`+(t?tx(x,y+10,t,17,f=='key'?'dk':'ink','middle'):'');
const paper=(x,y,w,h,L=[],f='bg')=>box(x-w/2,y-h/2,w,h,'ink',f)+L.map((l,i)=>{const a=Array.isArray(l)?l:[l];return tx(x-w/2+13,y-h/2+27+i*25,a[0],a[2]||16,a[1]||'ink')}).join('');
/* two people with something between them. o: l,r = who; lm,rm = mood; lt,rt = what they say (up to 2 lines); mid = svg around 0,0; mc = caption */
const scene=(svg,o)=>sized(svg,w=>{const n=w<560,W=n?440:740;sd=7;const man=(x,who,mood,d,t)=>{if(!who)return'';const y=n?178:140;return `<g transform="translate(${x} ${y})"><path d="M-34 172V88Q-34 46 0 46T34 88V172Z" fill="${V(who)}" stroke="${V('ink')}" stroke-width="2.6"/><g transform="scale(1.9)">${head(who,mood||'smile')}</g></g>`+(t?(()=>{const bw=n?Math.min(214,Math.max(...t.map(s=>s.length))*10.4+24):Math.max(...t.map(s=>s.length))*9.6+30,bx=n?(d>0?4:W-4-bw):(d>0?x-46:x+46-bw),bh=t.length*(n?24:23)+18,by=n?(100-bh):Math.max(4,84-bh);return box(bx,by,bw,bh)+`<path d="M${x-8} ${by+bh-1}l8 15l8-15z" fill="${V('bg')}" stroke="${V('ink')}" stroke-width="2.4" stroke-linejoin="round"/><path d="M${x-6} ${by+bh-2}h12" stroke="${V('bg')}" stroke-width="4"/>`+t.map((s,i)=>tx(bx+bw/2,by+26+i*(n?24:23),s,n?18:17,'ink','middle')).join('')})():'')};
svg.setAttribute('viewBox',`0 0 ${W} 300`);svg.innerHTML=`<g transform="translate(${W/2} ${n?196:150})${n?` scale(${o.ns||.88})`:''}">${o.mid||''}</g>`+man(n?56:80,o.l,o.lm,1,o.lt)+man(W-(n?56:80),o.r,o.rm,-1,o.rt)+ln(0,299,W,299,'ink',3)});
