CH['14']={alt:'A board with notes. Ana walks on while a worker takes a note.',
hero(s){scene(s,{l:'ben',r:'ana',lt:['Done already?'],rt:['The rest is on a note.'],mid:box(-118,-78,236,156)+[['mail to Ben','key',-104,-62],['look at EQ-1001','key',6,-54],['mail to Ana','key',-92,8],['look at EQ-1007','key',14,14]].map(([t,c,x,y],i)=>`<g transform="translate(${x} ${y}) rotate(${[-3,2,2,-2][i]})"><rect width="${t.length>12?100:92}" height="52" fill="${V('key')}" stroke="${V('ink')}" stroke-width="2"/><text x="${t.length>12?50:46}" y="31" font-size="11" font-weight="600" text-anchor="middle" style="fill:${V('dk')}">${t}</text></g>`).join('')})},
html:`
${step(1,'An email holds up a booking')}
<p>Ben would like an email when Ana says yes. So I open the code for the approval and add two lines: write the email, send the email.</p>
<p>Sending means talking to a mail server that belongs to somebody else. I can't repair it, and I can't make it faster. Go through a bad day:</p>
${fig('bad','')}

${step(2,'A promise that depends on a stranger')}
<p>The approval takes 30 milliseconds and only needs my own database. The email needs a machine that may be slow or away. By putting both into one step, I made the approval <b>as slow and as fragile as the mail server</b>.</p>
<p>The third case is the worst, because Ben believes the email. An email is a way of speaking, and Challenge 5 showed that you save first and speak afterwards.</p>
<p>Then why not send it right after the commit? If the program dies between the two, there's an approval without an email. Nobody finds out, because nobody knows that an email was supposed to go out.</p>

${step(3,'Now, never, or later')}
${options({q:'When to send the email',rows:[['During the approval','Simple. When Ana sees her answer, the email is out.','Ana waits for the mail server, and approvals fail when it\'s down.'],['Right after the commit, from memory','Ana doesn\'t wait.','If the program dies, the email is lost, and nobody knows.'],['Write a note, and let another program do it','Ana doesn\'t wait, and the note survives a crash.','Another program to run. The email comes a moment later, and in rare cases twice.']],pick:2,why:'The note. Ana\'s answer matters now, and the email can wait a few seconds. If the user is waiting for the result itself, such as a password check, doing it at once is right.'})}

${step(4,'A note in the same commit')}
<p>When Ana approves, two things are saved: the booking, and a note that says "send Ben an email". Both go into the same shard, <b>in the same commit</b>. So there's never an approval without a note, or a note without an approval. Ana gets her answer at once.</p>
<p>The note is called a <dfn>job</dfn>. A second program, a <dfn>worker</dfn>, takes one job after the other and does it. The list of jobs is a <dfn>task queue</dfn>.</p>
${fig('pic','')}
${like('It works like orders in a kitchen','The waiter writes an order, pins it to the board, and goes back to the guests.',[['The order on the board','The job'],['The cook','The worker'],['The waiter doesn\'t wait in the kitchen','Ana gets her answer at once']],'If a cook goes home in the middle of a dish, everybody in the kitchen sees it. If a worker dies, nobody sees anything. The job needs a time limit so that somebody else picks it up.')}

<h3>If the worker dies</h3>
<p>If the worker removed the job when it took it, a crash would lose the job. So it only marks it: "taken by worker 1, until 10:01". This is a <dfn>lease</dfn>. When the work is done, the job is removed. If the minute is over and the job is still there, another worker may take it.</p>
<p>The worker has two things to do: send the email, and remove the job. Stop it between them.</p>
${fig('twice','')}
<p>If it dies after sending, the next worker sends the email again. With the opposite order, the job would be gone first, and the email might never go out. <b>It may happen twice, or it may not happen at all. There's no third choice</b>, because the mail server and my database have no common commit.</p>
<p>I chose "at least once". Two emails are a nuisance. A missing reminder means a drill that nobody collects.</p>

<h3>Jobs that may run twice</h3>
<p>There's a second kind of job: "look at EQ-1001 at 2:30 PM". These replace the sweep from Challenge 5. A worker opens the item, and the desk applies its deadline. If such a job runs twice, the second run finds nothing left to do.</p>
<p>That's the best kind of job, one that says "make sure that" and not "do". For emails it isn't possible. I can only keep the gap small, about two milliseconds, and give both emails the same number so that a mail program can recognize them.</p>

<h3>Several workers, one list</h3>
<p>Two workers look for work at the same time, and both find the same oldest job. With an ordinary lock, the second one would wait for the first, and two workers would be as slow as one. So they ask the database for the oldest job <i>that nobody is holding</i>, and skip the others.</p>

<h3>Wait longer after each failure</h3>
<p>The mail server is down for an hour, and a thousand emails are waiting. If the workers tried again without a pause, the server would get a thousand requests in the moment it came back, and fail again.</p>
${fig('pause','')}
<p>So each job waits longer after each failure, up to an hour, plus a random bit so that they don't all come back together. After forty tries, about a day, the job stops trying. It stays in the list, marked, so that a person can look at it.</p>
${sys('14')}

${step(5,'Stopping the mail server')}
<p>I stopped the mail server, let it hang without answering, and switched off all workers. The emails went out when they could, and the bookings hardly noticed:</p>
${fig('','Half of the confirmations took less than',bars([['Before this chapter',28,'28 ms','good'],['With two busy workers',38,'38 ms','ben'],['With a mail server that hangs',30,'30 ms','ben']],38),'Measured, the slower of two runs each. Busy workers share the same computer, and that costs a few milliseconds.')}
<p><b>Making a promise no longer depends on spreading the news about it.</b></p>

${step(6,'Later, and sometimes twice')}
<p>The price is two more programs, an email that comes a little later, and the rare second email. The jobs also need attention: somebody has to look at the ones that gave up.</p>
<p>Something else is growing. Ana's yes now writes a booking, a line for the history, a notice, and a job. Next week there may be statistics, and then a map. Each time, I'd open the code of the booking and add another line. A booking shouldn't have to know everybody who is interested in it.</p>
${keep(['What the user doesn\'t have to wait for belongs in a job.','Save the job in the same commit as the change that needs it.','A job that somebody took becomes free again after a while, because its worker may die.','Across two systems there is no "exactly once". Choose "at least once", and make the second time harmless.'])}`,
init(){
pick('bad',{t:'Ana presses "Approve", and the email is sent right there',opts:[['The mail server is slow',chips([['booking','A'],['email... 8 seconds','r'],['answer','A']]),'Ana waits eight seconds for something she didn\'t ask for.','bad'],['It is down',chips([['booking','A'],['email fails','r'],['?','y']]),'Should the booking be refused because an email can\'t go out?','bad'],['The commit fails',chips([['email is out','g'],['the booking is undone','r']]),'Ben holds an email about a booking that doesn\'t exist.','bad']]});
flow('pic',{t:'Ana goes on, the worker does the rest',h:250,alt:'Ana talks to a copy, which saves booking and note in a shard. A worker takes the note and sends it to the mail server.',nodes:{a:[5,60,'ana'],x:[42,60,'a copy','',null,92],s:[90,60,'shard','booking + note',null,130],w:[90,190,'worker','',"new",100],m:[42,190,'mail server','not mine',"new",120],b:[5,190,'ben']},links:[['a','x','ana'],['x','s'],['w','s'],['w','m'],['m','b','ben']],plays:[['Ana approves',['a','x','s','x','a'],'Booking and note are saved in one commit. Ana has her answer.','good'],['Later',['w','s','w','m','b'],'The worker takes the note, sends the email, and only then takes the note down.']],cap:'If the lower half stands still, the upper half doesn\'t notice.'});
cut('twice',{t:'One email, and a worker that dies',word:'worker 1 dies here',hint:'let it die here',last:'nobody died',steps:[['','Mark the note: "taken, for 60 seconds"'],['','Send the email to Ben'],['','Take the note down']],from:1,end:k=>k==1?[chips([['no email yet',''],['a minute later: worker 2 takes it','y'],['email to Ben','g']]),'Ben gets one email, a bit late.','good']:k==2?[chips([['email to Ben','g'],['a minute later: worker 2 takes it','y'],['email to Ben, again','r']]),'Ben gets two emails. Nobody could know that the first one was already out.','bad']:[chips([['email to Ben','g'],['the note is gone','g']]),'One email. This is how it usually goes.','good']});
slide('pause',{t:'How long does an email wait after each failure?',min:1,max:12,at:3,label:v=>`After failure number ${v}`,html:v=>bars([['Longest pause',Math.min(3600,2**v),us2(Math.min(3600,2**v)),'cal']],3600),say:v=>v<5?['A short hiccup is over soon. It is worth trying again quickly.','']:v<11?['It is taking longer. Knocking more often would not help.','']:['An hour is the longest. The email tries about once an hour, until a day is over.','']});
function us2(s){return s<60?s+' seconds':s<3600?(s/60).toFixed(s<600?1:0)+' minutes':'1 hour'}
}};
