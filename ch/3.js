CH['3']={title:'Two people, one drill',q:'What happens when two people act at the same moment?',
hero(svg){sized(svg,w=>{const n=w<560,W=n?440:740,bx=n?137:236,bw=n?166:270,L=n?56:80,by=n?96:8,bh=n?150:206;let peg='';sd=7;for(let x=bx+14;x<bx+bw-6;x+=25)for(let y=by+18;y<by+bh-8;y+=25)peg+=`<circle cx="${x}" cy="${y}" r="2.6" fill="${V('soft')}" opacity=".5"/>`;
const arm=(d,c,k)=>`<path d="M${20*d} 74Q${52*d} 84 ${(n?46:62)*d} ${n?-34:40}" fill="none" stroke="${V(c)}" stroke-width="${k}" stroke-linecap="round"/>`;
const man=(x,who,sx,d)=>`<g transform="translate(${x} ${n?158:128})"><path d="M-34 172V88Q-34 46 0 46T34 88V172Z" fill="${V(who)}" stroke="${V('ink')}" stroke-width="2.6"/>${arm(d,'ink',17)}${arm(d,who,12)}<g transform="scale(1.9)">${head(who)}</g></g><g transform="translate(${sx} ${n?50:92}) rotate(${-4*d})">${box(-68,-42,136,84)}${tx(0,n?-8:-16,'R-1',n?27:22,'ink','middle',700)}${tx(0,n?22:8,'Confirmed',n?24:19,'good','middle',700)}${n?'':tx(0,30,'Sat, 2 to 5 PM',15,'ink','middle')}</g>`;
const cx=bx+bw/2+13;svg.setAttribute('viewBox',`0 0 ${W} 300`);svg.innerHTML=box(bx,by,bw,bh)+peg+`<path d="M${cx-3} ${n?146:80}v-26q0-9 10-9" fill="none" stroke="${V('ink')}" stroke-width="4" stroke-linecap="round"/><g transform="translate(${cx+(n?6:0)} ${n?166:108})">${drill(n?.66:1.02)}</g>`+man(L,'ben',n?82:185,1)+man(W-L,'cal',n?358:557,-1)+ln(0,299,W,299,'ink',3)+tx(W/2,n?276:252,'one drill',n?22:19,'ink','middle')});
},
html:`
${step(1,'The same drill, confirmed twice')}
<p>It's Saturday, just before 2 PM. Ben needs the drill until 5. Ana has allowed "Borrow now", so he presses the button, and the program says <b>Confirmed</b>. Ben plans his afternoon around that word. If somebody else is walking away with the drill when he arrives, the word was worthless.</p>
<p>So one rule stands above all others: <b>two bookings for the same item never overlap.</b> The program has kept this rule since Challenge 1. Cal wants the same drill for an hour. Move his booking and see what he's told.</p>
<figure>
<p class="t">The drill's Saturday. Ana lends it from 9 AM to 6:30 PM.</p>
<div class="cal" id="cal"></div>
<label for="calS">Cal wants to start at <span id="calT"></span></label>
<input type="range" id="calS" min="540" max="1050" step="15" value="960">
<p class="say" id="calSay" aria-live="polite"></p>
<figcaption>Solid is the booking. Striped is the half hour for the check. Two bookings may touch, but not overlap.</figcaption>
</figure>
<p>As long as people take turns at one keyboard, this works perfectly. Now I give everybody a screen of their own. No rule changes, and soon Ben and Cal are both told "Confirmed" for the same drill.</p>

${step(2,'Every yes has a gap in the middle')}
<p>Between Ben's question and the word "Confirmed", the program does two things:</p>
<ol><li><b>Check.</b> Look at the calendar. Is 2 to 5 PM free?</li><li><b>Change.</b> If so, write Ben's booking into the calendar.</li></ol>
<p>The order can't be different, because you have to look before you can decide. It's safe as long as the calendar stays the same between step 1 and step 2. The single keyboard made sure of that. While Ben's command ran, nobody else could type.</p>

<h3>Many people, one memory</h3>
<p>Now the program runs once, and everybody connects to it from their own terminal, a window in which you type commands. A running program is called a <dfn>process</dfn>. It has some memory, and it works through its code line by line. To serve several people at once, it needs several workers inside. Each worker is a <dfn>thread</dfn>, with its own place in the code and its own speed. I give every terminal one thread.</p>
<p>All threads of a process share <b>the same memory</b>. There's one calendar for the drill, and every thread can read it and write in it.</p>
<figure>
<p class="t">One process, three threads, one memory. Send a command.</p>
<svg id="arch" role="img" aria-label="Ben, Cal and Ana each have a line to their own thread inside the process. All three threads reach the same memory, which holds the calendar of the drill and the calendar of the tent."></svg>
<div class="row"><button class="b" data-go="0">Ben: drill</button><button class="c" data-go="1">Cal: drill</button><button class="a" data-go="2">Ana: tent</button><button id="goAll">All at once</button></div>
<figcaption id="archSay" aria-live="polite">The wavy lines are threads. Each one serves a single person, but they all work on the same calendars.</figcaption>
</figure>

<h3>You decide who moves</h3>
<p>Which thread moves next isn't up to the program. The computer lets one run for a moment, stops it wherever it is, and continues with another. A thread doesn't notice that it was stopped.</p>
<p>Take over that job. Ben and Cal both want 2 to 5 PM, and each thread has two steps. You choose whose step comes next.</p>
<figure id="race"></figure>
<p>There are six possible orders. In two of them, one person finishes before the other starts, and all is well. In the other four, both checks happen before the first change, and both people read "Confirmed".</p>
<p>Neither thread made a mistake. <b>Cal's check was true when he made it, and no longer true when he used it.</b> The bug is in the gap between check and change. When the result depends on who happens to run first, it's called a <dfn>race</dfn>. You'll find one wherever a program says "if it's free, take it" or "read the number, then add one".</p>

<h3>Why testing doesn't find it</h3>
<p>Four of six orders are wrong, so a test should notice at once. I let 100 people book the same slot at the same moment, and repeated that 1,000 times. There were <b>no double bookings</b>. In 40,000 rounds there were still none.</p>
<p>The reason is time. Python, the language I wrote this in, moves on to the next thread after about 5 milliseconds. A whole booking takes a few <i>micro</i>seconds, about a thousandth of that. Zoom in until you see the gap:</p>
<figure>
<p class="t">One thread's turn, and one booking inside it</p>
<svg id="zoom" role="img" aria-label="A ruler of 5 milliseconds with a booking of about 5 microseconds at its start."></svg>
<label for="zm">Zoom: <span id="zmT"></span></label>
<input type="range" id="zm" min="0" max="100" value="0">
<p class="say" id="zmSay" aria-live="polite"></p>
<figcaption>Drawn with a booking of 5 microseconds. The real one takes "a few".</figcaption>
</figure>
<p>The switch has to land inside that sliver, so the bad orders are possible but extremely rare. How rare depends on the length of the gap. In this model, 1,000 pairs of people press at nearly the same time. Make the gap longer.</p>
<figure>
<p class="t">1,000 pairs who press at nearly the same time</p>
<svg id="dots" role="img" aria-label="A field of 1,000 dots; red dots are double bookings."></svg>
<label for="gap">Time between check and change: <span id="gapT"></span></label>
<input type="range" id="gap" min="0" max="100" value="0">
<div class="row"><button id="again">Another 1,000 pairs</button></div>
<p class="say" id="gapSay" aria-live="polite"></p>
<figcaption>A model that runs on this page, not the real program. A pair is red if the second check comes before the first change.</figcaption>
</figure>
<p>I did the same to the real program. First I told Python to switch threads far more often, without touching my code. Then I added a pause of one millisecond between check and change:</p>
<figure>
<p class="t">100 people, one slot, 1,000 rounds: how many rounds ended with a double booking?</p>
<div class="bars" id="bars1"></div>
<figcaption>Measured with the real program. In the worst round of the last row, 44 people were told "Confirmed" for the same drill.</figcaption>
</figure>
<div class="ask"><svg viewBox="0 0 64 64" aria-hidden="true"><g transform="translate(32 37) scale(1.2)">${head('cal','oh')}</g></svg><p>But you put the pause in. So you made the bug!</p></div>
<p>The pause only makes it visible. You can pause a correct program anywhere, for as long as you like, and it stays correct. And pauses arrive by themselves, through a busy computer, a slow disk or a database across a network.</p>

${step(3,'Ideas that fail, and three that work')}
<p>Three ideas come up first. Each one makes the gap smaller or moves it, and none of them closes it.</p>
<figure><div class="lanes" id="lanes"></div></figure>
<p>To everybody else, check and change must look like <b>one single step</b>. Others may see the calendar before it or after it, never in the middle. Such a step is called <dfn>atomic</dfn>. There are several ways to get there:</p>
${options({q:'How to make check and change one step',rows:[['One thread does everything, in order','No two commands are ever in progress together. Very simple.','Everybody waits for everybody. If one command has to wait for a disk or a network, all of them do.'],['One lock for the whole program','Simple, and correct for every item.','Somebody who wants a tent waits for people who want a drill.'],['One lock per item','People wait only for others who want the same thing.','Many locks to handle. A command that needs two items at once can get stuck.']],pick:2,why:'One lock per item. Each item is decided on its own (Challenge 1), so waiting for somebody else\'s item gains nothing. If the program were small and never had to wait for anything, the single thread would be the better choice, because it can\'t go wrong.'})}

${step(4,'One key on one hook')}
<p>Picture a hook beside the drill's calendar, with one key on it. The rule is that <b>nobody touches the calendar without the key in their hand</b>. You take it, look, write, and hang it back. If the hook is empty, you wait.</p>
<p>In a program this is a <dfn>lock</dfn>: an object that only one thread can hold at a time. A thread that wants a taken lock goes to sleep and is woken when it's free. Here is the same game with two more steps. Try to break it.</p>
<figure id="lock"></figure>
<p>You can still stop Ben's thread in the worst place, between check and change. It makes no difference, because Cal's thread can't get to its check. When Cal finally looks, the calendar already shows Ben. The lock doesn't decide who comes first. It makes sure that the second one gets a true answer.</p>
${like('It works like the key to a shared room','One key hangs at the reception, and whoever has it is alone in the room.',[['The key','The lock'],['The room','The calendar of one item'],['Waiting at the reception','A thread that sleeps']],'A real door stays shut without the key. A lock in a program stops nobody who doesn\'t ask for it. It\'s an agreement, and one forgotten place in the code that writes without the key brings the race back.')}
<p>That's why the program has exactly one way to reach a calendar, and it takes the key for you. The key also goes back if the answer is no, or if something fails in the middle:</p>
<pre>with catalog.desk("EQ-1001") as desk:    # takes the key of the drill
    desk.borrow_now("Ben", until)        # check and change
                                         # the key goes back here</pre>

<h3>How much one key should open</h3>
<figure>
<p class="t">Five people press at the same moment</p>
<div class="row" role="group" aria-label="Size of the lock"><button id="one" aria-pressed="true">One key for everything</button><button id="per" aria-pressed="false">One key per item</button></div>
<div class="gn" id="gn"></div>
<p class="say" id="gnSay" aria-live="polite"></p>
<figcaption>Striped is waiting. Solid is having the key.</figcaption>
</figure>
<p>With one key for everything, Dee waits for three strangers although nobody else wants the ladder. Could the keys be even smaller, one for each day? Then a booking from Friday to Sunday would need three keys, and its check would be split again. The right size comes from the product: <b>lock what is decided together, no more and no less.</b></p>

<h3>Three mistakes with the key in place</h3>
<p><b>Reading the clock too early.</b> Ben has until 2:30 PM to collect the drill. At 2:29:59 Ana presses "handed over", but her thread has to wait for the key.</p>
<figure>
<p class="t">Ana presses at 2:29:59. The deadline is 2:30:00.</p>
<svg id="clock" role="img" aria-label="A time line in seconds with the press, the deadline and the moment when Ana's thread gets the key."></svg>
<label for="wt">Her thread waits for the key for <span id="wtT"></span></label>
<input type="range" id="wt" min="0" max="4" step="0.5" value="2">
<div class="clk"><div><b>Clock read before waiting</b><span id="ck1"></span></div><div><b>Clock read with the key in hand</b><span id="ck2"></span></div></div>
</figure>
<p>"What time is it?" is a check as well, and it can go stale while the thread waits. So the clock is read with the key in hand.</p>
<p><b>Reading without the key.</b> When Ana approves Ben's request, two records change: his is confirmed, and Cal's is declined. A reader without the key can land between them.</p>
<figure><p class="t">Ana approves R-1. Where does Cal look?</p>
<label for="pk">Move the moment when Cal looks</label>
<input type="range" id="pk" min="0" max="2" step="1" value="1">
<div class="tl" id="pkL"></div>
<p class="say" id="pkS" aria-live="polite"></p></figure>
<p><b>Holding the key while you wait for somebody.</b> Ben's laptop freezes while the program sends him the answer. If his thread still holds the key, the drill is closed for everybody.</p>
<figure><p class="t">Ben's laptop is frozen. Cal and Dee want the same drill.</p><div class="gn" id="talk"></div><figcaption>Striped is waiting for the key. Solid is having it. Dashed is Ben's thread, stuck while it sends, without the key.</figcaption></figure>
<p>So the thread prepares the answer with the key in hand, hangs up the key, and only then sends it.</p>

<h3>Two keys can block each other</h3>
<p>Suppose somebody could borrow the drill and the tent together, or neither. Ben's thread takes the drill's key first, and Ana's thread starts with the tent. Try to get them stuck.</p>
<figure id="dead"></figure>
<p>Each holds what the other one needs, and neither gives anything back. No error appears, and both sleep forever. This is a <dfn>deadlock</dfn>. I avoided it with a simple rule: <b>no command ever holds the keys of two items.</b></p>

<h3>What Cal is told</h3>
<p>"The slot is taken" is correct, but not helpful. The program should offer the next time that works. It could try every minute, but a "no" can only become a "yes" where something in the calendar ends. So it tries only those moments.</p>
<figure><p class="t">Finding the next free hour after 4 PM</p>
<div class="row"><button id="nfA">Try every minute</button><button id="nfB">Try only where something lets go</button></div>
<div class="cal" id="cal2"></div>
<p class="say" id="nfS" aria-live="polite">Two ways to look for the same answer.</p></figure>
<p>The offer holds nothing. It was true while the key was in hand, and somebody else may take the time a second later.</p>
${sys('3')}

${step(5,'The same test, with and without the lock')}
<p>I ran the test again: 100 people, one slot, 1,000 rounds, with the same eager switching and the same pause.</p>
<figure><p class="t">Rounds with a double booking, out of 1,000</p>
<div class="bars" id="bars2"></div>
<figcaption>Measured with the real program. With the lock, every round had exactly one winner.</figcaption></figure>
<p>Look at the first pair of bars. Without the lock 0, and with it 0. That test alone would prove nothing. The other zeros count, because the same test caught the bug before the lock was there. <b>A test that has never failed hasn't shown you anything yet.</b></p>
<p>Now try it yourself. This model puts everything together:</p>
<figure><p class="t">A Saturday rush: everybody presses within the same 10 milliseconds</p>
<div class="row" role="group" aria-label="Kind of lock"><button data-l="0" aria-pressed="true">No lock</button><button data-l="1" aria-pressed="false">One for everything</button><button data-l="2" aria-pressed="false">One per item</button></div>
<div class="ctl"><div><label for="pP">People: <span id="pPt"></span></label><input type="range" id="pP" min="2" max="200" value="100"></div>
<div><label for="pI">Different items: <span id="pIt"></span></label><input type="range" id="pI" min="1" max="40" value="10"></div></div>
<label for="pG">Time between check and change: <span id="pGt"></span></label><input type="range" id="pG" min="0" max="100" value="75">
<div class="out"><div><b id="oD"></b><span id="oDt"></span></div><div><b id="oW"></b>was the longest wait for a key</div></div>
<div class="row"><button id="pR">Run again</button></div>
<figcaption>A model on this page. Everyone picks one item by chance and wants the same time. Try a long gap with one key for everything, then with one key per item.</figcaption></figure>

${step(6,'What a lock costs, and where it ends')}
<p>A lock makes people wait, and the rule of one key at a time has a price too. When Ben asks "what have I borrowed?", the program opens the drill, closes it, and then opens the tent. His list isn't a snapshot of a single moment. No rule depends on two items at once yet, so I accepted that. Challenge 18 brings the first one that does.</p>
<p>Three things are still beyond this program:</p>
<ul><li><b>An answer that gets lost.</b> Ben's booking is written, and his connection breaks before "Confirmed" arrives. Does he have the drill? That's Challenge 4.</li>
<li><b>A program that stops.</b> The calendar and the lock are both in memory. That's Challenge 5.</li>
<li><b>A second program.</b> The hook hangs inside one process. A second copy would have its own calendar and its own hook. That's Challenge 9.</li></ul>
${keep(['A check is only true while nobody else can change the answer.','Lock what is decided together, no more and no less.','With the key in hand: read the clock, check, change, prepare the answer. Then let go, and only then send.','Rare isn\'t never. A pause anywhere must not break a correct program.'])}`,
init(){const calD=()=>{const s=+$('calS').value,ok=free(s);$('cal').innerHTML=grid()+bk('ben',840,1020,'Ben')+bk('calb',s,s+60,'Cal');$('calT').textContent=hm(s);
const o=$('calSay');o.className='say '+(ok?'good':'bad');o.textContent=ok?`Confirmed, ${hm(s)} to ${hm(s+60)}.`+(s==750?' It fits exactly: the check ends at 2 PM, when Ben begins.':''):`Refused. The slot is taken for part of that time. The next free time is 5:30 PM to 6:30 PM.`};
$('calS').oninput=calD;calD();
/* architecture */
{let W=0,run=0;const who=['ben','cal','ana'],nm=['Ben','Cal','Ana'],Y=i=>70+i*88;
sized($('arch'),w=>{W=w;const P=w<520?92:150,m=w-(w<520?116:190),h=300;$('arch').setAttribute('viewBox',`0 0 ${w} ${h}`);$('arch').style.height=h+'px';sd=11;
let s=box(P,6,w-P-6,288,'ink','bg','stroke-dasharray="7 7"')+tx(P+12,28,'the process',15,'soft');
s+=box(m,44,w-m-18,230,'ink','tint')+tx(m+10,66,'memory',15,'soft')+box(m+8,80,w-m-34,78,'ink','bg')+tx(m+16,102,'drill',15)+box(m+8,180,w-m-34,78,'ink','bg')+tx(m+16,202,'tent',15);
s+=`<g transform="translate(${m+(w-m-34)*.62} 124)">${drill(.34)}</g><path d="M${m+30} 246l${(w-m-80)/2} -32l${(w-m-80)/2} 32z" fill="${V('goodbg')}" stroke="${V('ink')}" stroke-width="2"/>`;
for(let i=0;i<3;i++){const y=Y(i),t=P+(w<520?36:60),q=i<2?120:220;s+=`<g transform="translate(26 ${y})">${head(who[i])}</g>`+tx(26,y+37,nm[i],14,who[i],'middle')+ln(50,y,t-14,y,who[i],2)+`<path d="M${t} ${y-26}q-15 9 0 17t0 17t0 17" fill="none" stroke="${V(who[i])}" stroke-width="5" stroke-linecap="round"/>`+ln(t+12,y,m+4,q,who[i],2)+`<circle id="tk${i}" r="8" cx="50" cy="${y}" fill="${V('key')}" stroke="${V('ink')}" stroke-width="2.4" opacity="0"/>`}
$('arch').innerHTML=s});
const send=i=>{const w=W,P=w<520?92:150,t=P+(w<520?36:60),m=w-(w<520?116:190),y=Y(i),q=i<2?120:220,c=$('tk'+i),pts=[[50,y],[t,y],[m+18,q],[t,y],[50,y]],t0=performance.now(),D=calm?1:2600;
const f=n=>{const u=Math.min(1,(n-t0)/D)*4,k=Math.min(3,Math.floor(u)),r=u-k,a=pts[k],b=pts[k+1];c.setAttribute('opacity',u<4?1:0);c.setAttribute('cx',a[0]+(b[0]-a[0])*r);c.setAttribute('cy',a[1]+(b[1]-a[1])*r);if(u<4)requestAnimationFrame(f)};requestAnimationFrame(f)};
const say=['Ben\'s line goes to Ben\'s thread, the thread works on the drill\'s calendar, and the answer goes back the same way.','Cal has a thread of his own. But it ends at the same calendar as Ben\'s.','Ana\'s thread works on the tent. She meets nobody there.'];
document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>{send(+b.dataset.go);$('archSay').textContent=say[b.dataset.go]});
$('goAll').onclick=()=>{[0,1,2].forEach(send);$('archSay').textContent='Ben\'s and Cal\'s threads reach the drill\'s calendar at the same moment. Until now, that could not happen.'}}
game($('race'),{title:'The drill, 2 to 5 PM. Whose step comes next?',names:nm2,btn:['b','c'],orders:1,init:()=>({book:[],ok:[]}),progs:[[chk,chg],[chk,chg]],bad:S=>S.book.length>1,end:endB,pre:[0]});
const take=k=>({n:`Take the key${k?' of the '+k:''}`,s:k?k+' key':'takes the key',can:S=>S[k||'k']==null,do:(S,i)=>S[k||'k']=i}),give={n:'Hang the key back',s:'key back',do:S=>S.k=null};
game($('lock'),{title:'Same drill, same two people, one key',names:nm2,btn:['b','c'],many:1,init:()=>({book:[],ok:[],k:null}),progs:[[take(),chk,chg,give],[take(),chk,chg,give]],bad:S=>S.book.length>1,end:endB,wait:i=>`${nm2[i]}'s thread wants the key, but the hook is empty. It sleeps until ${nm2[1-i]} is done.`,pre:[0,0]});
const both={n:'Book both',s:'books both',do:(S,i)=>S.n++},back={n:'Hang both back',s:'keys back',do:S=>{S.drill=S.tent=null}},NA=['Ben','Ana'];
game($('dead'),{title:'Both want the drill and the tent',keys:1,names:NA,cls:'an',btn:['b','a'],init:()=>({drill:null,tent:null,n:0}),progs:[[take('drill'),take('tent'),both,back],[take('tent'),take('drill'),both,back]],bad:()=>0,end:()=>['Both are done, one after the other. That was a lucky order. Start over and try to get them stuck.','good'],stuck:'Ben has the drill\'s key and waits for the tent\'s. Ana has the tent\'s and waits for the drill\'s. Neither will ever wake up.',wait:i=>`${NA[i]}'s thread sleeps until ${NA[1-i]} hangs the key back.`});
/* zoom */
{let w=0;const d=()=>{const z=Math.pow(500,+$('zm').value/100),k=w*z/5000,h=112;$('zoom').setAttribute('viewBox',`0 0 ${w} ${h}`);$('zoom').style.height=h+'px';sd=5;const B=5*k,c=(a,b,f)=>`<rect x="${a*k}" y="30" width="${Math.max(.6,(b-a)*k)}" height="42" fill="${V(f)}"/>`;
let s=`<clipPath id="zc"><rect width="${w}" height="${h}"/></clipPath><g clip-path="url(#zc)"><rect y="30" width="${w}" height="42" fill="${V('line')}"/>${c(0,2,'ben')}${c(2,3,'bad')}${c(3,5,'ben')}</g>`;
if(B>150)s+=tx(k,24,'check',15,'ben','middle')+tx(2.5*k,24,'gap',15,'bad','middle')+tx(4*k,24,'change',15,'ben','middle');else s+=tx(0,24,'one booking',15,'ben');
s+=tx(0,96,'0',14,'soft')+(z<1.02?tx(w,96,'5 ms: the next thread',14,'soft','end'):tx(w,96,(5000/z>=100?Math.round(5000/z):(5000/z).toFixed(0))+' µs',14,'soft','end'));$('zoom').innerHTML=s;$('zmT').textContent=Math.round(z)+'×';
$('zmSay').className='say '+(B>150?'':'soft');$('zmSay').textContent=z<1.02?'The booking is the thin line at the far left. The next switch is at the right edge.':B>150?`There it is. At this zoom, the next switch is ${Math.round(z)} screens to the right.`:`The next switch is now ${Math.round(z)} screen${Math.round(z)==1?'':'s'} to the right. Keep going.`};
sized($('zoom'),x=>{w=x;d()});$('zm').oninput=d}
/* dots */
{let U=[],w=0;const roll=()=>U=Array.from({length:1000},()=>Math.abs(Math.random()-Math.random())*1e4);roll();
const d=()=>{const g=us(+$('gap').value),cols=w<520?40:50,rows=1000/cols,c=w/cols,h=rows*c;$('dots').setAttribute('viewBox',`0 0 ${w} ${h}`);$('dots').style.height=h+'px';let n=0,a='',b='';U.forEach((u,i)=>{const x=(i%cols+.5)*c,y=(Math.floor(i/cols)+.5)*c,r=u<g;if(r)n++;const R=r?c*.42:c*.24;const p=`M${(x-R).toFixed(1)} ${y.toFixed(1)}a${R.toFixed(1)} ${R.toFixed(1)} 0 1 0 ${(2*R).toFixed(1)} 0a${R.toFixed(1)} ${R.toFixed(1)} 0 1 0 ${(-2*R).toFixed(1)} 0`;r?b+=p:a+=p});
$('dots').innerHTML=`<path d="${a}" fill="${V('soft')}" opacity=".55"/><path d="${b}" fill="${V('bad')}"/>`;$('gapT').textContent=ut(g);const o=$('gapSay');o.className='say '+(n?'bad':'soft');o.textContent=n?`${n.toLocaleString('en')} of 1,000 pairs were both told "Confirmed".`:'0 of 1,000. It looks perfect.'};
sized($('dots'),x=>{w=x;d()});$('gap').oninput=d;$('again').onclick=()=>{roll();d()}}
/* measured bars */
const R=[['As it is',0],['Python switches threads eagerly',91],['A pause of 1 ms in the gap',1000]],bar=(t,n,m)=>`<div><strong>${n.toLocaleString('en')}</strong>${t}<u><b style="width:${n/10}%"></b></u></div>`;
$('bars1').innerHTML=R.map(r=>bar(...r)).join('');$('bars2').innerHTML=R.map(r=>bar(r[0]+', without the lock',r[1])+bar(r[0]+', with the lock',0)).join('');
/* wrong ideas */
$('lanes').innerHTML=[['"Make it faster."',['B Ben: free','C Cal: free','B Ben writes','C Cal writes'],'A faster program has a smaller gap. You saw what a small gap does: it hides the problem until a day with many visitors.'],
['"Check a second time, just before writing."',['B Ben: free','C Cal: free','B Ben: still free','C Cal: still free','B Ben writes','C Cal writes'],'Now the gap is between the second check and the change. You could add a third check, and then the gap is after that one.'],
['"Write first, then look whether somebody else is there."',['B Ben writes','C Cal writes','B Ben: Cal is here!','C Cal: Ben is here!','B Ben gives up','C Cal gives up'],'Nobody is double booked, but nobody has the drill either, and it is free. They can both try again, and it can happen again.']].map(([t,s,x])=>`<div><p>${t}</p><div class="tl">${s.map(a=>`<span class="${a[0]}">${a.slice(2)}</span>`).join('')}</div><small>${x}</small></div>`).join('');
/* lock size */
{const P=[['Ben','drill','ben'],['Cal','drill','cal'],['Ana','tent','ana'],['Dee','ladder','soft'],['Eli','tent','soft']];$('gn').innerHTML=P.map(p=>`<span>${p[0]}: ${p[1]}</span><div><span class="w"></span><span class="k" style="background:${V(p[2]=='soft'?'line':p[2]+'bg')};border-color:${V(p[2])}"></span></div>`).join('');
const d=per=>{const q={};let tot=0,end=0;P.forEach((p,i)=>{const k=per?p[1]:'x',s=q[k]||0;q[k]=s+1;tot+=s;end=Math.max(end,s+1);const r=$('gn').querySelectorAll('div')[i];r.children[0].style.width=s*20+'%';r.children[1].style.left=s*20+'%';r.children[1].style.width='20%'});$('one').setAttribute('aria-pressed',!per);$('per').setAttribute('aria-pressed',per);$('gnSay').textContent=per?'Everybody is done after 2 turns. Cal waits for Ben, and Eli waits for Ana, since they want the same thing.':'Everybody is done after 5 turns. Dee waits for three strangers to get a ladder that nobody else wants.'};
$('one').onclick=()=>d(false);$('per').onclick=()=>d(true);d(false)}
/* talk */
$('talk').innerHTML=[['Send, then let go',0],['Ben',0,0,100,0],['Cal',1,0,0,100],['Dee',2,0,0,100],['Let go, then send',0],['Ben',0,0,14,0,1],['Cal',1,14,14,14],['Dee',2,28,14,28]].map(a=>a.length<3?`<b style="grid-column:1/-1;margin-top:8px;font-weight:600">${a[0]}</b>`:`<span>${a[0]}</span><div>${a[4]?`<span class="w" style="width:${a[4]}%"></span>`:''}${a[3]?`<span class="k" style="left:${a[2]}%;width:${a[3]}%;background:${V(['benbg','calbg','line'][a[1]])};border-color:${V(['ben','cal','soft'][a[1]])}"></span>`:''}${a[5]?`<span class="k" style="left:15%;width:85%;background:${V('bg')};border-color:${V('ben')};border-style:dashed"></span>`:''}</div>`).join('');
/* clock */
{let w=0;const d=()=>{const v=+$('wt').value,X=s=>16+(w-32)*s/5,h=104;$('clock').setAttribute('viewBox',`0 0 ${w} ${h}`);$('clock').style.height=h+'px';sd=3;let s='';if(v)s+=`<rect x="${X(.5)}" y="42" width="${X(.5+v)-X(.5)}" height="18" fill="${V('anabg')}" stroke="${V('ana')}" stroke-dasharray="4 4"/>`;s+=ln(4,60,w-4,60)+ln(X(1.5),24,X(1.5),72,'bad',3)+tx(X(1.5)+6,30,'deadline',15,'bad');for(let i=0;i<5;i++)s+=ln(X(i+.5),56,X(i+.5),64,'ink',2)+tx(X(i+.5),84,['2:29:59','2:30:00',':01',':02',':03'][i],w<440&&i<2?13:14,'soft','middle',400);
s+=`<circle cx="${X(.5+v)}" cy="51" r="9" fill="${V('key')}" stroke="${V('ink')}" stroke-width="2.4"/>`;$('clock').innerHTML=s;const f=x=>{const q=59+x;return q<60?`2:29:${q}`:`2:30:0${q-60}`};$('wtT').textContent=v==0?'no time at all':v+(v==1?' second':' seconds');const late=v>=1;
$('ck1').innerHTML=late?`<span class="bad">"It is 2:29:59, so he may have it." Handed over after the deadline, at ${f(v)}.</span>`:`<span class="good">Handed over in time.</span>`;$('ck2').innerHTML=late?`<span class="good">"It is ${f(v)}." The booking has expired, so the handover is refused.</span>`:`<span class="good">Handed over in time.</span>`};sized($('clock'),x=>{w=x;d()});$('wt').oninput=d}
/* peek */
{const T=[['R-1 Pending','R-2 Pending','','Before: two requests are waiting for Ana. True.'],['R-1 Confirmed','R-2 Pending','bad','In the middle: Ben has the drill, and yet Cal\'s request for the same time still looks open. This was never true.'],['R-1 Confirmed','R-2 Declined','good','After: Ben has it, and Cal has lost. True.']];const d=()=>{const t=T[$('pk').value];$('pkL').innerHTML=`<span class="B">Ben: ${t[0]}</span><span class="C">Cal: ${t[1]}</span>`;$('pkS').className='say '+t[2];$('pkS').textContent=t[3]};$('pk').oninput=d;d()}
/* next free */
{let run=0;const base=grid()+bk('ben',840,1020,'Ben');const show=(s,ok)=>$('cal2').innerHTML=base+bk('calb',s,s+60,'Cal');show(960);
const go=(L)=>{const id=++run;let i=0;$('nfS').className='say';const f=()=>{if(id!=run)return;const s=L[i],ok=free(s);show(s);$('nfS').textContent=ok?`${hm(s)} fits. Found after ${i+1} looks.`:`${hm(s)}? No.`;if(ok)$('nfS').className='say good';else{i++;setTimeout(f,L.length>9?35:1100)}};if(calm&&L.length>9)i=90;f()};
$('nfA').onclick=()=>go(Array.from({length:91},(_,i)=>960+i));$('nfB').onclick=()=>go([960,1050])}
/* playground */
{let L=0;const N=(a,b)=>a.textContent=b;const d=()=>{const n=+$('pP').value,k=+$('pI').value,g=us(+$('pG').value);N($('pPt'),n);N($('pIt'),k);N($('pGt'),ut(g));const A=Array.from({length:n},()=>[Math.random()*1e4,Math.floor(Math.random()*k)]).sort((a,b)=>a[0]-b[0]),done={},win={},fr={};let W=0;
for(const [t,i] of A){let s=t;if(L){const q=L==1?'x':i;s=Math.max(t,fr[q]||0);W=Math.max(W,s-t);fr[q]=s+(done[i]!=null&&done[i]<=s?1:g)}if(done[i]==null||s<done[i]){win[i]=(win[i]||0)+1;done[i]=Math.min(done[i]??1/0,s+g)}}
const w=Object.values(win),x=w.filter(v=>v>1).length;$('oD').className=x?'bad':'good';N($('oD'),x);N($('oDt'),`of ${w.length} item${w.length==1?' was':'s were'} promised more than once`);N($('oW'),W?ut(W):'0')};
document.querySelectorAll('[data-l]').forEach(b=>b.onclick=()=>{L=+b.dataset.l;document.querySelectorAll('[data-l]').forEach(c=>c.setAttribute('aria-pressed',c==b));d()});['pP','pI','pG'].forEach(i=>$(i).oninput=d);$('pR').onclick=d;d()}
/* two programs */
}};
