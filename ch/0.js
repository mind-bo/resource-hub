CH['0']={alt:'Ana asks whether the drill was given back. Ben says yes. Between them hangs an empty hook.',
hero(s){scene(s,{l:'ana',r:'ben',lm:'oh',lt:['Did you bring','it back?'],rt:['Yes! Didn\'t I?'],mid:box(-105,-70,210,150)+`<path d="M-3 -52v18q0 8 9 8" fill="none" stroke="${V('ink')}" stroke-width="4" stroke-linecap="round"/>`+`<g transform="translate(-4 12)" opacity=".18">${drill(.8)}</g>`+tx(0,110,'the drill was here',18,'ink','middle')})},
html:`
${step(1,'Ana and Ben disagree about a drill')}
<p>Ana lent her cordless drill to Ben on Saturday. Today is Wednesday, and the hook in her garage is empty. Ben is sure that he brought it back. Ana is sure that he didn't. Both are honest.</p>
<p>ResourceHub is an app for neighbors who lend each other things, and it exists to prevent this conversation. Later it will serve thousands of people from many machines. None of that helps if the app can't answer one question about one drill: <b>where does this loan stand, and what may happen next?</b></p>
<p>So the first version is as small as possible. It has one item, one keyboard and no network. Its only job is to never lose track of that one loan.</p>

${step(2,'Separate notes can contradict each other')}
<p>The obvious way to track a loan is to note each fact you care about. Was the drill returned? Is it lost? Do the two people disagree about it? That gives you three checkboxes. Try them.</p>
${fig('flags','')}
<p>Three boxes can be ticked in eight ways, and only four of the eight describe something that can be true. Nothing stops the program from storing the other four. One forgotten line of code is enough, and the drill is lost and returned on the same evening.</p>
<p>More careful programming doesn't solve this. The storage allows three independent answers, but the facts aren't independent: a loan is in one situation at a time. <b>The shape of the data allows situations that the real world doesn't.</b></p>

${step(3,'Three boxes, or one word')}
<p>There are two ways to deal with the impossible combinations. You can keep the boxes and check them everywhere, or you can choose a form of storage that can't express them.</p>
${options({q:'How to store where a loan stands',rows:[['Checkboxes','You can add a new fact without touching the others.','Every part of the program has to guard against impossible combinations.'],['One word out of a fixed list','Contradictions can\'t be stored at all.','You have to work out the complete list of situations first. Adding one later means checking every step again.']],pick:1,why:'The one word. A loan has only a handful of situations and they hardly ever change, so writing the full list costs one afternoon. A contradictory record costs an argument between neighbors. If the facts were independent, such as "has a case" and "needs a battery", checkboxes would be right.'})}

${step(4,'One word, and a list of allowed steps')}
<p>Each loan gets exactly one word that says where it stands. There are five: Active, Return claimed, Disputed, Returned and Lost.</p>
<p>The word also answers the second half of the question, what may happen next. From each word only a few steps lead on. I wrote those steps down, and <b>the program refuses every step that isn't on the list</b>. Here is the loan. You can press any button at any time, as real people do.</p>
${fig('loan','')}
<p>The word is called a <dfn>state</dfn>, and a record that moves only along listed steps is a <dfn>state machine</dfn>. Notice how few rules it needs. There's no rule that says "a settled loan can't be disputed". Nobody listed that step, so it doesn't exist.</p>
<p>"Return claimed" is the state that prevents the argument in the garage. Ben saying that he brought the drill back and Ana agreeing are two different events. With only "out" and "back", the program would have to believe one of them. With a state in between it can record what is actually known: Ben says so, and Ana hasn't answered.</p>
${like('It works like tracking a parcel','A tracking page shows one status at a time, and the statuses come in a sensible order.',[['The parcel\'s current status','The state of the loan'],['"Delivered" can\'t be followed by "being packed"','Only listed steps are allowed'],['The courier scans the parcel at each stop','A person presses a button']],'A courier\'s scan is a fact. In a loan, two people may report opposite things, so this list needs states for "one side says so" and "they disagree". A parcel page has no such states.')}

<h3>One drill needs three records</h3>
<p>Could the drill itself have one state as well? Take this situation: the drill works, Ben has it today, and Cal was promised it for tomorrow. "Working", "out" and "reserved" are all true at once.</p>
<p>They don't contradict each other, because they answer three different questions. So there are three records, each with its own state:</p>
<ul><li><b>The item:</b> is this drill fit to be lent?</li><li><b>The reservation</b> (I also call it a booking): who was promised it, and when?</li><li><b>The loan:</b> who is holding it?</li></ul>
<p>Move through one weekend and watch which of the three changes.</p>
${fig('week','')}
<p>Twice, two records change at the same moment. At the handover, the promise is fulfilled and the loan begins. When Ana confirms the return, the loan ends and the drill waits for its inspection. The program treats each pair as one step: both changes happen, or neither does.</p>

<h3>When nobody does anything</h3>
<p>Ben asks for the drill while Ana is on holiday. Or Ana says yes, and Ben never comes. Without a limit, the drill would stay promised forever. So the rules contain three deadlines:</p>
${table(['If nobody','within','then'],[['approves a request','24 hours','it expires'],['collects the drill','30 minutes after the start','the booking expires, and others can have the drill'],['answers "it is back"','48 hours','the loan is disputed, and a neutral person looks at it']])}
<p>How does the program notice that 30 minutes are over? One way is an alarm for every booking. That's a lot of alarms, and an alarm doesn't ring if the program is off at that moment.</p>
<p>There's a simpler way. If nobody uses the program after 2:30 PM, nobody can see an outdated record. It only has to be right in the moment when somebody asks. <b>Before it carries out any command, it reads the clock and applies everything that has expired since the last one.</b></p>
${fig('late','')}
<p>The answers are the same as with a perfect alarm, and there's no alarm that could fail. Even in the last chapters, with twenty programs running, no answer depends on an alarm being on time.</p>
${sys('0')}

${step(5,'Trying every combination')}
<p>With a handful of states and a handful of steps, you can list every combination: each step from each state, allowed and forbidden. My tests do exactly that. This is the only chapter in which I can say that I tried everything.</p>
${ask('ben','And how do you test "48 hours without an answer"? Do you wait two days?')}
<p>No. The program never reads the clock on the wall by itself. The current time is handed to it with each command, like any other input. A test simply hands it a time that's two days later.</p>

${step(6,'What the simple version costs')}
<p>Two prices come with this design. A new situation, such as "the drill was stolen", can't be added in passing: I have to decide how it connects to every other state. And because the program only catches up when somebody uses it, it can't act by itself. It never reminds Ben of anything. Challenge 5 deals with that.</p>
<p>The larger limit is that the program knows only "the drill", and only one booking for it. If Cal books it for a Saturday in two weeks, nobody can borrow it today, although it's hanging unused in the garage. It needs names for many items, and it needs a calendar.</p>
${keep(['If facts exclude each other, store one word and not several boxes.','List the steps that are allowed. Everything else is refused without a rule of its own.','When one word can\'t answer the question, you may be asking two questions.','Treat time as an input. A program that catches up before it answers doesn\'t need alarms.'])}`,
init(){
{const on=[0,0,0],N=['returned','lost','disputed'],T={'000':['It is out. Fine.','good'],'100':['It is back. Fine.','good'],'010':['It is gone. Sad, but it makes sense.','good'],'001':['They disagree. That can happen.','good'],'110':['Returned and lost? Where is it, then?','bad'],'101':['It is returned, and they still argue about whether it is?','bad'],'011':['Lost, and at the same time not settled?','bad'],'111':['Returned, lost and disputed. The program will believe anything.','bad']},seen={},el=$('flags');
const d=()=>{const k=on.join('');seen[k]=1;el.innerHTML=`<p class="t">Three boxes about one loan</p><div class="row">${N.map((n,i)=>`<button aria-pressed="${!!on[i]}">${on[i]?'☑':'☐'} ${n}</button>`).join('')}</div><p class="say ${T[k][1]}" aria-live="polite">${T[k][0]}</p><figcaption>You have seen ${Object.keys(seen).length} of 8 combinations.</figcaption>`;el.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{on[i]^=1;d();el.querySelectorAll('button')[i].focus()})};d()}
{const S=['Active','Return claimed','Disputed','Returned','Lost'],A=[['Ben: "It is back"',{Active:'Return claimed'}],['Ana: "Yes, I have it"',{Active:'Returned','Return claimed':'Returned'}],['Ana: "No, it isn\'t"',{'Return claimed':'Disputed'}],['Referee: it came back',{Disputed:'Returned'}],['Referee: it is lost',{Disputed:'Lost'}]];let at='Active',path=['Active'],msg=['Ben has the drill. What happens next?','soft'];const el=$('loan');
const d=()=>{el.innerHTML=`<p class="t">The loan of the drill</p>${chips(S.map(s=>[s,s==at?'y':path.includes(s)?'':'f']))}<div class="row">${A.map(a=>`<button>${a[0]}</button>`).join('')}<button>Start over</button></div><p class="say ${msg[1]}" aria-live="polite">${msg[0]}</p><figcaption>Yellow is where the loan stands now. The referee is a neutral person who settles disputes.</figcaption>`;el.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{if(!A[i]){at='Active';path=[at];msg=['Ben has the drill. What happens next?','soft']}else{const n=A[i][1][at];if(n){msg=[`${at} becomes ${n}.`+(n=='Returned'||n=='Lost'?' This is an end. No step leads on from here.':''),'good'];at=n;path.push(n)}else msg=[`Refused: the loan is ${at}, and that step does not start there.`,'bad']}d();el.querySelectorAll('button')[i].focus()})};d()}
{const W=[['Friday, 10 AM','Ben asks for the drill','In service','Pending','none yet','010'],['Friday, 6 PM','Ana says yes','In service','Confirmed','none yet','010'],['Saturday, 2:10 PM','Ana hands over the drill','In service','Fulfilled','Active','011'],['Saturday, 5 PM','Ben says it is back','In service','Fulfilled','Return claimed','001'],['Saturday, 5:05 PM','Ana agrees','Awaiting inspection','Fulfilled','Returned','101'],['Saturday, 5:20 PM','Ana has checked it','In service','Fulfilled','Returned','100']];
slide('week',{t:'One loan, three records',min:0,max:5,at:0,label:v=>`${W[v][0]}: ${W[v][1]}`,html:v=>cards([['Item',W[v][2]],['Reservation',W[v][3]],['Loan',W[v][4]]].map((c,i)=>[c[0],c[1],W[v][5][i]=='1'?'y':''])),say:v=>[[...W[v][5]].filter(x=>x=='1').length==2?'Two records change together, or not at all.':'One record changes.',''],cap:'Yellow is what has just changed.'})}
pick('late',{t:'Ben was due at 2 PM and has until 2:30 PM. He never comes. When does somebody look?',opts:[['at 2:20 PM',cards([['The clock says','2:20 PM'],['Catch up','nothing has run out'],['The answer','Confirmed for Ben']]),'Ben still has ten minutes.','soft'],['at 2:31 PM',cards([['The clock says','2:31 PM'],['Catch up','the booking expired at 2:30 PM','y'],['The answer','the drill is free']]),'The record changes now, and it says 2:30 PM.','good'],['on Sunday',cards([['The clock says','Sunday, 9 AM'],['Catch up','the booking expired on Saturday at 2:30 PM','y'],['The answer','the drill is free']]),'Eighteen hours late, and the answer is exactly the same.','good']]})
}};
