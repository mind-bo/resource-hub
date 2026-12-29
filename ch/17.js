CH['17']={alt:'Cal asks what is free on Saturday. Ana holds up a list that is already written.',
hero(s){scene(s,{l:'cal',r:'ana',lt:['Free on Saturday?'],rt:['Here you go.'],mid:paper(0,4,170,160,[['Free on Saturday','soft',16],['kayak   all day','ink',17],['tent    from 1 PM','ink',17],['drill   until 1:30','ana',17],['ladder  all day','ink',17]])})},
html:`
${step(1,'"What is free on Saturday?"')}
<p>"What's free on Saturday from 2 to 5?" It's the most natural question in the whole app. And there's no table that has the answer.</p>
<p>With 400 people using the app, every second search is told to come back later.</p>

${step(2,'The same work, thousands of times')}
<p>There are the owner's windows and blocks. There are bookings and loans, with the 30 minutes for the inspection after each. To answer for <i>one</i> item, the database has to put all of that together. Then it does the same for the next item. If many are free, it's done after twenty. If none is, it has to go through all hundred thousand. That was left open in Challenge 7.</p>
<p>Now look at one drill for one week. Its calendar changes perhaps ten times: somebody books, somebody cancels. And it's searched for thousands of times. Each time, the program works out the same free times from the same bookings, and throws the result away.</p>
${fig('often','')}

${step(3,'Work when asked, or work when something changes')}
${options({q:'When to work out the free times',rows:[['At every search','Always up to date, and nothing extra is stored.','The same work thousands of times.'],['At the first search, then keep the answer','That is the cache from Challenge 6, and it exists already.','Each question is a bit different: 2 to 5, 2 to 6, Sunday. A kept answer rarely fits the next one.'],['At every change, in a form that fits all questions','Searching becomes looking up.','A second form of the data to store and keep correct, and it\'s a moment late.']],pick:2,why:'At every change, because an item is searched for far more often than it changes. In an app where people write much more than they read, such as one that records measurements, the first option would win.'})}
<p>What's kept isn't an answer. It's the drill in a form <i>from which every such question can be answered easily</i>.</p>

${step(4,'A second form, made for searching')}
${fig('form','')}
<p>The left form is good for deciding. Each fact is there once, and one lock guards it. The right one is good for searching. The same information is prepared for the question, and an index leads straight to it. I call this second form a <dfn>view</dfn>. Keeping separate forms for writing and for reading is known as <dfn>CQRS</dfn>, a big name for a simple thought: <b>what's good for deciding needn't be good for looking.</b></p>
${like('It works like the departure board at a station','The board is worked out from timetables, tracks and delays, so that you only have to look up.',[['Timetables, tracks and delays','The bookings in the shards'],['The board','The view'],['Somebody updates the board when a train changes','The builder']],'If the board is wrong, you might miss your train. Here the view never has the last word. When you press "Borrow now", the desk checks the real data again.')}

<h3>Who keeps the view up to date?</h3>
<p>The booking could do it itself. Then every booking would become slower, and Challenge 15 would be undone. But there's a tape on which every change is announced. So the reader that kept the history gets a bigger job, and a new name: the <b>builder</b>. It still keeps the history, and now the free times too. It reads "something happened to EQ-1001" and rewrites the lines of the drill.</p>
<p>It could work out the new calendar from the event: "approved, so minus 2 to 5". But then it would have to know all the rules of the desk, for eighteen kinds of events, and it would go wrong the moment an event came twice. It does something more modest. It goes to the shard and asks: <b>"What does the drill look like now?"</b> And it writes down what it hears. If an event comes twice, it asks twice and writes the same thing.</p>

<p>That leaves three situations in which the view could still show something wrong: two builders at once, your own latest change, and time passing.</p>
<h3>Two builders at once</h3>
<p>Normally there's one builder. But when it's restarted, the old one may still be finishing its last line while the new one has already begun. Then two of them write about the same drill, and one is slow.</p>
${fig('old','')}
<p>So every line carries a number: "as of change 12". Whoever wants to write a line with 11 finds that there's a 12 already, and leaves it. <b>Old never replaces new.</b></p>
${fig('new','')}

<h3>Your own change is always there</h3>
<p>Ana blocks her drill for Saturday and looks at her list right away. The view doesn't know about it yet. Her number says: twelve changes in the shards, eleven have arrived in the views. So the shards answer, in the old, slow way, but only for her, and only for a moment.</p>
<p>So the old way isn't thrown away, and it's a good kind of insurance. Whenever anything's wrong with the views, whether they're missing, broken or just being rebuilt, the shards answer. It takes longer, and it's right.</p>
<h3>When only the clock has moved</h3>
<p>Time is the exception, as in Challenge 7. At 5:01 PM, the drill is overdue. Nobody did anything, so there's no event, and the builder sleeps. So each line also says until when it's good. After that moment, the lists that matter to Ben and Ana ask the desk instead.</p>
${sys('17')}

${step(5,'Faster, and deleted on purpose')}
<p>I ran the searches from Challenge 16 again, with 200 and with 400 people.</p>
${fig('gain','')}
<p>With 400 people, the old version had also told half of the searches to try again later. Now it's about 2 of 100.</p>
<p>Because the views are made from the shards, they contain nothing that couldn't be made again. I tried it: I deleted everything while people were searching and booking, and had it rebuilt. Nobody saw a wrong answer in the meantime, only slower ones. If you ever wonder whether something is a copy or the truth, ask yourself: <b>would I dare to delete it?</b></p>

${step(6,'The same facts, stored twice')}
<p>The price is a second form of the same facts, a builder that keeps it correct, and a short delay. Others see a change a moment later, normally well within five seconds. (If the announcer stops, it takes longer. Challenge 19 deals with that.) And if the drill in the list was taken in that very second, the desk says no, as it has since the first day.</p>
<p>The app is fast. But a rule from the very first list of wishes is still missing: nobody may borrow more than three things at once. It sounds like the easiest of all. You count, and if it's three, you say no. But where do you count?</p>
${keep(['If something is read far more often than it changes, work it out when it changes.','What is good for deciding needn\'t be good for looking.','Don\'t work it out from the news. Ask how things are now.','A view must be something that you can throw away.'])}`,
init(){
slide('often',{t:'One drill, one week',min:10,max:5000,step:10,at:2000,label:v=>`The drill is part of ${v.toLocaleString('en')} searches, and changes 10 times`,html:v=>bars([['Work it out for each search',v,v.toLocaleString('en')+' times'],['Work it out for each change',10,'10 times','good']],5000),say:v=>v<30?['With so few searches, it is hardly worth the trouble.','soft']:[`${Math.round(v/10).toLocaleString('en')} times less work.`,'good'],cap:'The numbers are made up. The shape is what matters.'});
$('form').innerHTML=`<p class="t">The same Saturday, in two forms</p>${cards([['In the shard, for deciding','open from 9 to 6:30<br>R-1, Ben, Confirmed, 2 to 5<br>30 minutes for the check after each'],['In the view, for searching','free from 9:00 to 1:30<br>free from 5:30 to 6:30','g']])}<div class="row"><button aria-pressed="false">Free from 2 to 5?</button><button aria-pressed="false">Free from 10 to 12?</button></div><p class="say" aria-live="polite">Ask the right form a question.</p><figcaption>The free time ends at 1:30 and not at 2:00, because the next borrower also needs 30 minutes for the check afterwards.</figcaption>`;
[...$('form').querySelectorAll('button')].forEach((b,i,B)=>b.onclick=()=>{B.forEach(x=>x.setAttribute('aria-pressed',x==b));const s=$('form').querySelector('.say');s.className='say '+(i?'good':'bad');s.textContent=i?'Is there a line that holds 10 to 12? Yes, the first one. Free.':'Is there a line that holds 2 to 5? No. Not free. No booking had to be looked at.'});
const W=[{n:'Ask the shard',s:S=>'hears: change '+S.db,do:(S,i)=>S.r[i]=S.db},{n:'Write the line',s:(S,i)=>'writes '+S.r[i],do:(S,i)=>S.v=S.r[i]}];
game($('old'),{title:'Two builders write the line of the drill. In between, it changes',names:['One','Two'],head:['Slow builder','Quick builder'],btn:['b','c'],let:['B','C'],init:()=>({db:11,v:10,r:[]}),progs:[W,[{n:'Ben cancels: change 12',s:'change 12',do:S=>S.db=12},...W]],show:S=>chips([['the shard: change '+S.db,''],['the view: as of change '+S.v,S.v==S.db?'g':S.v==11&&S.db==12?'r':'y']]),pre:[0],bad:S=>S.v<S.db,end:S=>S.v<S.db?['The view is stuck at change 11. Nobody will correct it until the drill changes again.','bad']:['The view is up to date. Try to let the slow one write last.','good']});
const W2=[W[0],{n:'Write it, if it is newer',s:(S,i)=>S.r[i]>S.v?'writes '+S.r[i]:'leaves '+S.v,do:(S,i)=>{if(S.r[i]>S.v)S.v=S.r[i]}}];
game($('new'),{many:1,title:'The same, but nobody replaces a higher number',names:['One','Two'],head:['Slow builder','Quick builder'],btn:['b','c'],let:['B','C'],init:()=>({db:11,v:10,r:[]}),progs:[W2,[{n:'Ben cancels: change 12',s:'change 12',do:S=>S.db=12},...W2]],show:S=>chips([['the shard: change '+S.db,''],['the view: as of change '+S.v,S.v==S.db?'g':S.v==11&&S.db==12?'r':'y']]),pre:[0],bad:S=>S.v<S.db,end:()=>['The view is up to date, whoever finishes last.','good'],tally:n=>[`1,000 orders, and ${n} times an old line at the end.`,'good']});
$('gain').innerHTML=`<p class="t">95 of 100 searches came within</p>${bars([['200 people, before',301,'301 ms'],['200 people, now',51,'51 ms','good'],['400 people, before',479,'479 ms'],['400 people, now',119,'119 ms','good']],479)}<figcaption>Measured. The goal is 300 ms.</figcaption>`;
}};
