CH['18']={alt:'Ben holds three tickets, and reaches for a fourth.',
hero(s){scene(s,{l:'ben',r:'ana',lt:['One more?'],rt:['That\'s your fourth.'],rm:'oh',mid:['drill','tent','saw'].map((t,i)=>`<g transform="translate(${-74+i*74} -20) rotate(${(i-1)*5})">${box(-33,-38,66,76,'ink')}${tx(0,-6,'place '+(i+1),14,'soft','middle')}${tx(0,18,t,18,'ink','middle')}</g>`).join('')+`<rect x="-33" y="40" width="66" height="50" rx="8" fill="none" stroke="${V('bad')}" stroke-width="3" stroke-dasharray="7 6"/>`+tx(0,72,'?',24,'bad','middle')})},
html:`
${step(1,'Ben ends up with four things')}
<p>In the list of wishes for ResourceHub, one line sounds quite harmless: "A member may have three open borrowings at most." So that one person doesn't empty the whole neighborhood.</p>
<p>Ben has two things. He asks for two more at the same moment, one from each shard. Both desks ask around: how many does he have? "Two." Both say yes, and now he has four.</p>

${step(2,'The rule needs data from both shards')}
<p>In Challenge 1 this would have been a single line of code: count, and compare with three. Today, the drill lives in shard 2 and the kayak in shard 1. Each desk knows its own item and nothing else. That was exactly the beauty of the cut in Challenge 13, and the new rule cuts right across it. It isn't about an item. It's about Ben.</p>
<p>So it's the race of Challenge 3, now between two shards. The count needs a place of its own, with a lock, that every borrowing of Ben's has to pass. The members' database is a good one, because Ben has a row there already.</p>
<p>But now a booking consists of two steps in two databases, and there's no common commit. In Challenge 13 I could avoid this with a cut in the right place. This time I can't.</p>

${step(3,'Which step comes first?')}
<p>One of the two databases has to change first, and the program can die right after it. See what each order leaves behind.</p>
${fig('first','')}
${options({q:'How to change two databases for one booking',rows:[['Promise, then count','Ben hears "Confirmed" quickly.','A promise may have to be broken.'],['Claim a place, then promise','A promise is never broken.','After a crash, Ben has one place too few until somebody tidies up.'],['Both at once, with two-phase commit','Both databases change together.','Both hold their locks and wait. If the one who leads it dies, they\'re stuck until somebody comes.']],pick:1,why:'Claim first. A lost place is a nuisance for half a minute and can be repaired. A broken promise can\'t. Two-phase commit wins when the moment in between must never be visible, and when somebody is always there to repair it.'})}
<p><b>First take what you can give back. Then promise what you can't.</b></p>

${step(4,'A chain of steps that can be taken back')}
<p>The places aren't a number, "2 of 3". They're rows with a name: "place for request 7f3a". From a number you can't tell which place has been left behind. From a name you can. A confirmed booking or an open loan uses one place, and a request that waits for the owner uses none. When Ana confirms the return, the place is free again.</p>
<p>Ben claims place 3. Then he asks the desk for the drill, and the desk says no, because Cal has it. So Ben's place is given back, and he has a free place again. A chain of steps like this, in which each step has another one that takes it back, is called a <dfn>saga</dfn>.</p>
${like('It works like buying a ticket and returning it','You buy the train ticket first. If the hotel is full, you return the ticket.',[['Buying the ticket','Claiming a place'],['Booking the hotel','Asking the desk for the drill'],['Returning the ticket','Giving the place back']],'Returning isn\'t undoing. For a moment the ticket was really sold, and somebody else may have found the train full. A transaction hides such a moment. A saga can\'t, so it\'s the weaker of the two.')}

<h3>Tidying up, and a trap</h3>
<p>Now and then a copy will die between the two steps and leave a place behind. So a worker looks at all places that are older than 30 seconds. Is there a booking that belongs to it? If not, give the place back. That sounds reasonable, and it's how I first built it.</p>
<p>Then I tested it with a copy that wasn't dead. It was only frozen. Ben has two open borrowings.</p>
${fig('naive','')}
<p>Ben has four things. The worker looked, and saw no booking. That was true, but <i>not yet</i> isn't the same as <i>never</i>. The frozen copy woke up and went on where it had stopped. For it, no time had passed.</p>
<p>The worker can't reach the frozen copy. But it knows where that copy has to go next: to the desk of the drill, with its request tag. So the worker goes there first, and leaves an answer under this tag: "No." The desk gives the first answer to every repeated question, as it has since Challenge 4. Only then does the worker give the place back. When the copy wakes up and asks, there's an answer already.</p>
${fig('cured','')}
<p><b>To be sure that something will never happen, it isn't enough to see that it hasn't. You have to prevent it, at the place where it would happen.</b></p>

<h3>A process that takes days</h3>
<p>A booking is a chain of two steps. A whole loan is a longer one, and it has the same problem: something may stop in the middle. Ben asked on Friday, Ana approved in the evening, he collects the drill on Saturday, and brings it back at five. For days, somebody has to remember what comes next.</p>
<p>You could write a program that does this from top to bottom: wait for the approval, wait for the pickup, wait for the return. It would read beautifully. But it would sleep nearly all the time, and at the next update it would be stopped, with everything it had in its memory.</p>
${fig('days','')}
<p>So the process isn't a program that waits. <b>It's a row in the database.</b> Whenever something happens, a program called the <b>workflow</b> opens the row, asks "what's true now, and what follows from it?", writes down the next thing to wait for, and closes it again. That takes a few milliseconds. In between, there's nothing running that could die.</p>
<p>Two things may wake it: an event, when somebody did something, and the clock, when nobody did. The event is quick, but it may be delayed. The clock doesn't depend on anybody. So a loan goes on even when Kafka is down, just a bit more slowly.</p>
${sys('18')}

${step(5,'Stopping it at 1,196 places')}
<p>A chain with this many links can break in many places. So I didn't pick the places by hand. A test stopped the program <i>at every single point</i> where it talks to a database, 1,196 of them, and then let the others tidy up. In the end, every open borrowing had exactly one place, and no place was left over.</p>

${step(6,'A moment in between that others can see')}
<p>The price is a booking in two steps instead of one, a program that tidies up, and a short time in which Ben may have one place too few. For every step I also had to write the step that takes it back.</p>
<p>Several parts still exist only once. Most of them are noticed at once when they fail. The announcer is a quiet one. If it stops, people can still book, and nothing looks broken. But no notice goes out, the lists of other people get old, and most loans move on late. So I start a second announcer. What could go wrong?</p>
${keep(['A rule about a person needs one place that everything about that person has to pass.','Take first what you can give back. Promise afterwards.','"Hasn\'t happened" isn\'t "will never happen". Block the way first, then tidy up.','What takes days is a row, and not a program that waits.'])}`,
init(){
pick('first',{t:'Two databases, and a crash between them',opts:[['Promise, then count',chips([['"The drill is yours."','g'],['count: that was the fourth','r'],['take the drill away again?','r']]),'A promise would have to be broken.','bad'],['Claim a place, then promise',chips([['place 3 is claimed','g'],['crash','r'],['the place is empty','y'],['somebody gives it back','g']]),'For half a minute, Ben has one place too few. Nobody was promised anything.','good'],['Both at once',chips([['both databases: "I could"','y'],['crash','r'],['both wait, with their locks','r']]),'It exists, and is called two-phase commit. If the one who leads it dies, both are stuck until somebody comes.','bad']]});
const show=S=>chips([['places in use: '+S.p+' of 3',''],['really borrowed: '+S.o,S.o>3?'r':'g'],...(S.no?[['answer for 7f3a: "no"','y']]:[])]);
const mk=c=>({names:['Copy','Others'],let:['B','C'],btn:['b','c'],head:['The copy (may freeze)','The others'],init:()=>({p:2,o:2,cl:0,ok:0,no:0,back:0}),show,pre:[0],progs:[[{n:'Claim a place for the drill',s:'place 3 claimed',do:S=>{S.p++;S.cl=1}},{n:'Confirm at the desk',s:S=>S.no?'hears "no"':'confirms the drill',do:S=>{if(!S.no){S.o++;S.ok=1}}}],[...(c?[{n:'No booking after 30 s? Leave a "no" at the desk',s:S=>S.ok?'there is a booking':'leaves a "no"',do:S=>{if(!S.ok)S.no=1}}]:[]),{n:c?'Then give the place back':'No booking after 30 s? Give the place back',s:S=>(c?S.no:!S.ok)?'gives it back':'all is well',do:S=>{if(c?S.no:!S.ok)S.p--}},{n:'Ben also wants the kayak',s:S=>S.p<3?'he gets the kayak':'"3 is the most"',do:S=>{if(S.p<3){S.p++;S.o++}}}]],bad:S=>S.o>3,end:S=>S.o>3?['Ben has four things, although the most is three.','bad']:S.no?['Three things. The copy woke up too late, and heard "no".','good']:['Three things, as it should be. Now let the copy sleep until the others are done.','good']});
game($('naive'),{title:'First try: the worker just gives the place back',...mk(0)});
game($('cured'),{title:'Second try: the worker goes to the desk first',...mk(1),many:1,tally:n=>[`1,000 orders, and ${n} times a fourth thing.`,'good']});
const D=[['Friday, 10 AM','Ben asks for the drill','the approval','Expired after 24 hours'],['Friday, 6 PM','Ana says yes','the pickup','a reminder at 1 PM, Expired at 2:30 PM'],['Saturday, 2:10 PM','Ana hands over the drill','the return','a reminder at 4 PM, overdue at 5 PM'],['Saturday, 5 PM','Ben says it is back','Ana\'s OK','a reminder after a day'],['Saturday, 5:05 PM','Ana confirms','nothing. The place is free again','finished']];
slide('days',{t:'One loan, as a row',min:0,max:4,at:1,label:v=>D[v][0],html:v=>cards([['What happened',D[v][1]],['The row says: waits for',D[v][2],'y'],['If only time passes',D[v][3]]]),say:v=>[v<4?'If every program is killed now, nothing is lost. Whoever starts next reads the row.':'The process is over.','good']});
}};
