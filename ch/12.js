CH['12']={alt:'Two databases side by side. The second repeats what the first says. Ben cannot find his booking in it.',
hero(s){scene(s,{l:'ben',r:'cal',lm:'oh',lt:['Where\'s my booking?'],rt:['It\'s fast now!'],mid:cyl(-66,6,100,120,'bg','main')+cyl(66,6,100,120,'bg','replica')+`<path d="M-12 -4h22m-8 -7l8 7l-8 7" fill="none" stroke="${V('ink')}" stroke-width="3"/>`+tx(-66,38,'R-1',17,'good','middle')+tx(66,38,'...',20,'bad','middle')})},
html:`
${step(1,'Searches fill the database')}
<p>With two hundred people clicking around for one minute, the database worked for 82 seconds in total, spread over several processor cores. Only a small part of that was bookings. Nearly all of it was searches: "drill, Saturday", "tent, next week", "something for a garden party".</p>
<p>Bookings have to compete with all those searches. And a fourth copy of the program wouldn't help, because the copies aren't what's busy.</p>

${step(2,'Reading and deciding share one machine')}
<p>The database does two different jobs. It <i>decides</i> bookings, which needs the latest data and a lock. And it <i>answers</i> searches, which needs a lot of computing, and may be a few seconds old. Both jobs compete for the same processor.</p>
<p>A second database could take over the searches. But then there are two places with the same data, and Challenge 9 showed where that leads. So which of the two is right when they differ?</p>

${step(3,'One that decides, and how closely the other follows')}
<p>The first decision is easy: only <i>one</i> database accepts changes. That's the <b>main database</b>. The second one repeats what the first one did, and it can only be read. It's called a <dfn>replica</dfn>. The harder decision is whether "Confirmed" waits until the replica has the booking too.</p>
${options({q:'Should a booking wait for the replica?',rows:[['Wait for it','Both are always equal. You can read from either one.','Every booking takes a trip to another machine. If the replica stops, all bookings stop.'],['Don\'t wait','Bookings are as fast as before, and the replica may fail without harm.','The replica is always a little behind.']],pick:1,why:'Not waiting. I added the replica to speed things up, and it shouldn\'t be able to stop a booking. The price is a delay that I have to handle. A bank that must never lose a confirmed payment would choose to wait.'})}

${step(4,'The replica repeats, and one number tells how far it is')}
<p>How does the replica know what to repeat? Before a database changes anything, it writes down what it's going to do, so that it can recover after a crash. That list contains every change in the right order. So the main database sends this list to the second machine, which carries it out line by line.</p>
${fig('pic','')}
<p>This way of working, without waiting, is called <dfn>asynchronous</dfn> replication. The delay is usually a third of a millisecond. After a hiccup in the network, it can be seconds.</p>
${like('It works like taking notes in a lecture','One person speaks, and another writes down every sentence.',[['The speaker','The main database'],['The notes','The replica'],['The writer is a sentence behind','The delay']],'A writer leaves things out and shortens others. A replica repeats every change exactly and in order. It\'s only late, never different.')}

<h3>Ben can't find his booking</h3>
<p>For Cal, who's just looking around, a second doesn't matter. But Ben presses "Borrow now", reads "Confirmed", and opens his Activity page. Today the replica is three seconds late.</p>
${fig('lag','')}
<p>Somebody who has just read "Confirmed" and then finds nothing will think that it failed, and will book again. <b>Other people's changes may arrive a moment late. Your own may not.</b></p>
<p>Three simple rules nearly work:</p>
${table(['The rule','Where it fails'],[['After a change, read from the main database for five seconds.','The replica may be eight seconds late.'],['Remember in Ben\'s browser that he has just booked.','Ben looks on his other phone.'],['Use the replica only if it\'s less than a second behind.','Ben\'s booking may be half a second old.']])}
<p>All three guess. There's an exact question instead: <i>has the replica already received Ben's last change?</i></p>

<h3>One number per person</h3>
<p>Each member gets a counter. When Ben changes something, his counter goes up by one, <i>in the same commit</i> as the change. So the counter reaches the replica together with the booking.</p>
<p>When Ben opens a list, the program asks both databases for his number. If the main one says 7 and the replica says 6, something of his is still on its way, and the main database answers. If both say 7, the replica has everything that Ben ever did.</p>
${fig('num','')}
${ask('cal','I only look, so my two numbers always match. Do I get yesterday\'s list if the replica is stuck?')}
<p>Without another rule, yes. So the program also asks how old the replica's data is. If it's more than four seconds, the main database answers for everybody. <b>The number protects Ben, and the age protects Cal.</b></p>

<h3>Two good ideas that harm each other</h3>
<p>A search is answered by the replica, one second behind. The result goes into the shared cache from Challenge 11 under the current version. But that version promises "made after the last change", and the replica didn't have the last change yet. Everybody would get an old list with a fresh label.</p>
<p>It's the slow reader from Challenge 6 again, and this time the slow reader is a database. So a list from a replica that's behind may be shown once, but it's never kept.</p>
${sys('12')}

${step(5,'Where the work went')}
<p>I let the same 200 people click for one minute again, and added up how long each database was working.</p>
${fig('','How long each database worked, for one minute with 200 people',bars([['Before: the only database',82,'82 seconds'],['Now: the main database',8,'8 seconds','good'],['Now: the replica',80,'80 seconds','cal']],82),'Measured.')}
<p>The total hasn't gone down. It even went up a little. But the searches moved to a machine that no booking has to wait for.</p>

${step(6,'A second machine, and always a little late')}
<p>The price is a second machine and the rules about who may read where. Without the replica, "Ben sees his own booking" was simply true. Now the program has to make sure of it.</p>
<p>The replica also doesn't replace the main database if that one dies. It might lack the last bookings, for which somebody has already read "Confirmed". And somebody would have to decide that the main database is really dead and not just silent. That question returns in Challenge 20.</p>
<p>More replicas help with more searches. They don't help with more bookings, because every booking still goes through the main database, and each replica has to repeat it. If writing itself becomes too much, the data has to be divided.</p>
${keep(['Only one place accepts changes. The others repeat.','A copy is late. You can\'t forbid that, but you can detect it.','A person\'s own changes must be there at once. A counter that travels with the change makes it exact.','Don\'t keep in the cache what was made from old data.'])}`,
init(){
flow('pic',{t:'Bookings to the main database, searches to the replica',h:250,alt:'Ben books at the main database through a copy. The main database sends its list of changes to the replica. Cal searches at the replica.',nodes:{b:[5,60,'ben'],c:[5,190,'cal'],x:[40,60,'a copy','',null,92],y:[40,190,'a copy','',null,92],m:[88,60,'main','takes changes',null,128],r:[88,190,'replica','repeats',"new",128]},links:[['b','x','ben'],['c','y','cal'],['x','m'],['y','r'],['m','r','good']],plays:[['Ben books',['b','x','m','x','b'],'The main database saves it, and Ben reads "Confirmed". The replica isn\'t asked.'],['The change travels',['m','r'],'A moment later, the replica repeats it.'],['Cal searches',['c','y','r','y','c'],'The replica answers. The main database has no work with it.']]});
slide('lag',{t:'Ben booked at 10:00:00. The replica gets it at 10:00:03',min:0,max:5,at:1,label:v=>`Ben opens Activity at 10:00:0${v}`,html:v=>cards([['The main database','R-1, Ben, Confirmed','g'],['The replica',v<3?'nothing from Ben yet':'R-1, Ben, Confirmed',v<3?'r':'g']]),say:v=>v<3?['If the replica answers, Ben\'s booking is missing.','bad']:['Now it doesn\'t matter who answers.','good']});
const N=(m,r,old,t,c)=>cards([['Main: Ben\'s number',''+m],['Replica: Ben\'s number',''+r,m==r?'g':'r'],['Age of the replica',old+' seconds',old>4?'r':'g']]);
pick('num',{t:'Who may answer?',opts:[['Ben has just booked',N(7,6,3),'The main database. Something of Ben\'s is still on its way.',''],['Three seconds later',N(7,7,0),'The replica. It has everything that Ben ever did.','good'],['The replica is stuck',cards([['Main: Cal\'s number','2'],['Replica: Cal\'s number','2','g'],['Age of the replica','40 seconds','r']]),'The main database. Cal misses nothing of his own, but the list would be too old.','']],cap:'If the replica doesn\'t answer at all, the main database takes over the reading, and nobody sees an error.'});
}};
