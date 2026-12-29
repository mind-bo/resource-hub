'use strict';
/* #c3 shows chapter 3, and an empty address shows the start page. A chapter is loaded the first time it is opened. */
{
const load=n=>CH[n]?Promise.resolve():new Promise((ok,no)=>{const s=document.createElement('script');s.src=`ch/${n}.js`;s.onload=ok;s.onerror=no;document.body.append(s)});
const key=()=>{const m=/^#c(\d+(?:-5)?)$/.exec(location.hash);return m&&ORD.includes(m[1].replace('-','.'))?m[1].replace('-','.'):null};
let now;
/* the six steps, always in sight; the one being read is yellow */
const strip=()=>{const H=[...$('main').querySelectorAll('h2[id^=s]')],b=document.createElement('nav');b.className='steps';b.setAttribute('aria-label','Steps of this chapter');b.innerHTML=H.map(x=>{const k=x.id[1];return `<button><b>${k}</b> ${['Problem','Cause','Options','How it works','Test','Price'][k-1]}</button>`}).join('');$('main').prepend(b);const B=[...b.children];B.forEach((x,i)=>x.onclick=()=>H[i].scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'}));
const at=()=>{if(!b.isConnected)return removeEventListener('scroll',at);let k=0;H.forEach((x,i)=>{if(x.getBoundingClientRect().top<160)k=i});B.forEach((x,i)=>i==k?x.setAttribute('aria-current','step'):x.removeAttribute('aria-current'))};addEventListener('scroll',at,{passive:true});at()};
const show=async()=>{const n=key(),me=now=n||'start';
if(!n&&location.hash&&$('main').dataset.at=='start'){document.getElementById(location.hash.slice(1))?.scrollIntoView();return}
try{await load(me)}catch{$('main').innerHTML='<p>This chapter could not be loaded. Please reload the page.</p>';return}
if(me!=now)return;const c=CH[me];$('main').dataset.at=me;document.title=n?`${TITLES[n][0]} · ResourceHub, step by step`:'ResourceHub, step by step';
$('top').innerHTML=n?`<nav aria-label="Site"><a href="#start">ResourceHub, step by step</a><a href="#chapters">All chapters</a></nav><p>Challenge ${n} · ${TITLES[n][2]}</p><h1>${TITLES[n][0]}</h1><p>${TITLES[n][1]}</p><svg role="img" aria-label="${c.alt}"></svg>`:c.top;
$('main').innerHTML=c.html;c.hero&&c.hero($('top').querySelector('svg'));c.init&&c.init();document.querySelectorAll('.sys').forEach(f=>drawSys(f,f.dataset.c));if(n)strip();
const i=ORD.indexOf(n),nx=n?ORD[i+1]:'0',pv=n&&ORD[i-1],T=k=>TITLES[k][0],h=k=>'#c'+k.replace('.','-');
const card=(k,l,c)=>`<a class="${c}" href="${h(k)}"><small>${l}</small><b>${k}. ${T(k)}</b><span>${TITLES[k][1]}</span></a>`;
$('foot').innerHTML=n?`<nav class="pn" aria-label="Previous and next chapter">${pv?card(pv,'← Previous chapter','pv'):''}${nx?card(nx,'Next chapter →','nx'):''}</nav><nav aria-label="Site"><a href="#chapters">All chapters</a><a href="#start">Starting page</a><a href="#feedback">Feedback</a></nav>`:`<p><a class="go" href="${h('0')}">Start with Challenge 0: ${T('0')}</a></p>`;
const to=!n&&document.getElementById(location.hash.slice(1));if(to)to.scrollIntoView();else scrollTo(0,0)};
addEventListener('hashchange',show);show();
}
