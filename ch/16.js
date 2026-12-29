CH['16']={alt:'A long queue at one counter. Ana waits behind many searches.',
hero(s){scene(s,{l:'ana',r:'cal',lm:'sad',lt:['Just one yes...'],rt:['Still searching...'],mid:box(-118,-60,236,124)+Array.from({length:18},(_,i)=>`<circle cx="${-96+(i%6)*38}" cy="${-36+Math.floor(i/6)*38}" r="12" fill="${V(i==17?'ana':'cal')}" stroke="${V('ink')}" stroke-width="2.4"/>`).join('')+tx(0,90,'17 searches, 1 approval',17,'ink','middle')})},
html:`
${step(1,'Slow searches stop all bookings')}
<p>I had switched off every helper once, and booking always went on. Then I tried something different. I switched nothing off and only made the searches <i>slow</i>. Four people borrowed drills, sixty others searched, for 25 seconds.</p>
${fig('','How many bookings were confirmed in 25 seconds?',bars([['All is well',700,'700','good'],['Searches are slow',8,'8 (only 11 were tried)'],['Searches are slow, and the replicas say nothing',0,'0 (only 4 were tried)']],700),'Measured.')}
<p>No booking needs a search. And still, a few slow searches brought everything to a halt. How can that be?</p>

${step(2,'Whoever waits is holding something')}
<p>If you call a shop that has closed for good, you hear at once: "This number is not in service." You go somewhere else. If somebody picks up and says "one moment, please", and then nothing, you wait. And while you wait, <i>your</i> line is busy too.</p>
<p>It's the same with programs. A dead machine says no at once. A slow one takes your question and keeps you. Whoever waits is holding something: a thread, or a connection to the database. And there's only a limited number of those. Each copy has 40 threads. Move the slider, and look at what happens to Ana, who only wants to press "Approve".</p>
${fig('threads','')}
<p>Ana's approval would take 30 milliseconds. She isn't waiting for the database, and she isn't waiting for her drill. She's waiting for <i>a free thread</i>. The slow searches have spread to things that have nothing to do with them.</p>
<h3>Three good rules, one disaster</h3>
<p>In the logs I found that my own protections had made it worse. Each of these rules was sensible when I wrote it:</p>
<ul><li>"If a shard has no free connection for three seconds, treat it as dead." But it wasn't dead. The program itself had used up all the connections. So bookings were refused too.</li><li>"If a copy doesn't answer for five seconds, the door asks the next one." So the slow search was done <i>once more</i>, somewhere else.</li><li>"And leave that copy out for three seconds." Soon all three were left out. The door said "nobody there" 4,064 times, although all of them were running.</li></ul>
<p><b>Busy looked like dead, and the treatment for dead creates more work.</b> That's how something slow turns into something that's down.</p>

${step(3,'Make searches faster, or keep them apart')}
${options({q:'What to do about slow searches that stop bookings',rows:[['More threads','Easy, one number to change.','The same thing happens a little later, and the database gets even more work at once.'],['Make every search fast','The cause is gone.','Another part will be slow one day, and everything stops again.'],['Limit how much a slow part can hold','A slow part stays a problem of its own, whichever part it is.','Some people hear "try again" although machines are free.']],pick:2,why:'The limits. Something will always get slow, but I can decide what it takes along with it. An approval is worth more to this app than a sixth search. If only one part could ever be slow, repairing that part would be better. Challenge 17 does that for the searches as well.'})}

${step(4,'Three limits: time, silence and share')}
<h3>Every wait gets an end</h3>
<p>Nobody waits forever. But the lengths have to fit together. Say the database would give up after six seconds, and the door after five. Then the door has long gone, and the database is still working for somebody who isn't there. Such a limit is a <dfn>timeout</dfn>.</p>
${fig('limits','')}
<p>Whoever is further inside gives up earlier. The figure shows a single try. If the door asks a second and a third copy, its waits add up, and Ben's browser may give up first. Then it asks again with the same tag, and nothing is done twice.</p>
<p>There's a second trap. If the copy stops waiting, the database doesn't notice. It goes on computing. That's why it gets a limit of its own: a search may take one second there, and then the database itself stops it.</p>

<h3>Don't ask again for a while</h3>
<p>With limits, each wait has an end. But if a part hangs for an hour, every single request still waits for it, up to the limit, and gets nothing. After the first few, that's a waste.</p>
<p>The fuse box in your house has an answer to this. After a fault it cuts the circuit, and the circuit stays off until a person resets it. A <dfn>circuit breaker</dfn> in a program does the same with questions, with one difference: it resets itself. After a rest, it lets one question through to see whether the part answers again. The cache already had a small one in Challenge 11. Now every part gets one.</p>
${fig('breaker','')}
<p>The hard part is deciding <i>what counts as a failure</i>. "The slot is taken" is an answer. "That search is too much for me" is an answer too. And if all the program's own connections are in use, then the program is the one that's busy. Only silence counts. With that rule from the start, the first of the three rules above wouldn't have done any harm.</p>

<h3>A fixed share for searches</h3>
<p>And if a search is really just slow, and not silent? Then no breaker opens, and that's right. But forty of them still take all the threads.</p>
<p>So of the 40 threads in each copy, searches may use five at the same time. The sixth hears at once: "Many people are searching at this moment. Try again in a few seconds." Go back to the slider above and switch the wall on.</p>
${like('It works like the walls in a ship','A hole fills one chamber, and the ship stays afloat.',[['A chamber','The share of one kind of work'],['Water','Slow searches'],['The other chambers stay dry','Bookings still find a free thread']],'A ship\'s walls are fixed when it\'s built, and no chamber turns away water. This wall is only a number that I chose, and it works by sending people away.')}
<p>This is called a <dfn>bulkhead</dfn>, after those walls. Isn't it unfriendly to send somebody away while 35 threads are free? It's honest. A quick "not now" is better than half a minute of waiting followed by nothing. And Ana's yes gets through.</p>

<h3>Decide who may repeat</h3>
<p>There's one more thing that makes a bad moment worse: trying again. Say the browser tries four times. For each of these, the door tries three copies. And if each copy tried the shard three times as well:</p>
${fig('retry','')}
<p>The shard is overloaded, and that's why it gets 36 times the work. So I decided who may repeat. The browser may, up to four times, and only for a change, because that carries a request tag. It waits longer before each try, plus a random bit, or everybody would come back in the same second. The door gives a request to each copy once at most. And a copy doesn't ask again if a question was too slow the first time.</p>
${sys('16')}

${step(5,'The same slow searches again')}
<p>I repeated the test from the beginning: four people borrow, sixty search, and the searches are slow.</p>
${fig('','Bookings confirmed in 25 seconds, with slow searches',bars([['Before',8,'8'],['Now',700,'700 of 700','good']],700),'Measured. Of 100 bookings, 95 took less than about 60 ms, as on a normal day.')}
<p>The searches are still slow. Nothing here has cured them. But now they're slow by themselves.</p>

${step(6,'Some people are sent away')}
<p>The price is that somebody hears "not now" while the machine still has room. And every limit is a number that I had to choose. If it's too low, people are refused for no reason. If it's too high, it protects nothing.</p>
<p>Bookings are safe from slow searches. But with 400 people, every second search now hears "try again in a few seconds". That's polite, but it isn't an answer. The searches themselves have to get lighter.</p>
${keep(['Slow is worse than dead, because it holds on to you.','Every wait has an end, and the inner one ends before the outer one.','Only silence means "away". A no is an answer.','Give the unimportant a fixed share, so that it can\'t take everything.','Decide who may repeat. Each retry waits longer, plus a random bit.'])}`,
init(){
{const el=$('threads');let v=4,wall=0;el.innerHTML=`<p class="t">40 threads in one copy. Each search takes 4 seconds</p><div class="dots" aria-hidden="true" style="display:grid;grid-template-columns:repeat(20,1fr);gap:4px"></div><div class="out2"></div><label for="thS"></label><input type="range" id="thS" min="0" max="20" value="4"><div class="row"><button aria-pressed="false">Wall: at most 5 searches</button></div><p class="say" aria-live="polite"></p><figcaption>A model: threads in use = searches per second × 4 seconds.</figcaption>`;const d=()=>{const want=v*4,s=Math.min(want,wall?5:40),full=!wall&&want>=40;el.querySelector('.dots').innerHTML=Array.from({length:40},(_,i)=>`<i style="aspect-ratio:1;border-radius:50%;border:2px solid ${V(i<s?'cal':i==s?'ana':'line')};background:${i<s?V('cal'):i==s?V('ana'):'transparent'}"></i>`).join('');el.querySelector('label').textContent=`${v} new searches per second`;el.querySelector('.out2').innerHTML=chips([[s+' threads search','C'],full?['Ana waits outside','r']:['Ana has a thread','A'],...(wall&&want>5?[['the other searches: "try again"','y']]:[])]);const p=el.querySelector('.say');p.className='say '+(full?'bad':'good');p.textContent=full?'All threads are taken. Ana can\'t approve, and nobody can borrow.':'Ana\'s approval is through in 30 ms.';el.querySelector('button').setAttribute('aria-pressed',!!wall)};el.querySelector('input').oninput=e=>{v=+e.target.value;d()};el.querySelector('button').onclick=()=>{wall=!wall;d()};d()}
$('limits').innerHTML=`<p class="t">Who gives up when?</p>${bars([['The database stops waiting for a lock',3,'3 seconds','good'],['The copy stops waiting for the database',4,'4 seconds','ben'],['The door stops waiting for the copy',5,'5 seconds','cal'],['Ben\'s browser stops waiting for the door',10,'10 seconds','ana']],10)}<figcaption>Each limit counts for one try. The one inside gives up first, so whoever is outside still hears why.</figcaption>`;
pick('breaker',{t:'The cache falls silent',opts:[['All is well: closed',chips([['a request','B'],['asks the cache','g'],['answer','g']]),'Everybody asks. This is the normal state.','good'],['Silence: open',chips([['a request','B'],['doesn\'t even ask','y'],['takes the database','g']]),'For one second, nobody asks. Nobody waits either.',''],['After a rest: half open',chips([['one request','B'],['asks the cache','y'],['all others don\'t ask',''],['answer? then closed again','g']]),'One single request tries it. If the answer comes, everybody may ask again. If not, the rest begins anew.','']],cap:'The rest is 1 second for the cache, 5 for a database and 30 for the mail server, where nobody is in a hurry.'});
{const c=[4,3,3];slide('retry',{t:'One press of a button, with the shard overloaded',min:1,max:3,at:3,label:v=>['Only the browser repeats','The browser and the door repeat','The browser, the door and the copy repeat'][v-1],html:v=>`<div style="display:grid;grid-template-columns:repeat(12,1fr);gap:5px">${Array.from({length:c.slice(0,v).reduce((a,b)=>a*b)},()=>`<i style="height:20px;border-radius:5px;background:${V('bad')}"></i>`).join('')}</div>`,say:v=>[`The shard gets up to ${c.slice(0,v).reduce((a,b)=>a*b)} questions for one press${v==1?'':': '+c.slice(0,v).join(' × ')}.`,v==1?'':'bad'],cap:'An example. This is what can happen if every layer means well.'})}
}};
