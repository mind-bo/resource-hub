CH['10']={alt:'Ben and Cal reach for the same ledger. Ben holds a key.',
hero(s){scene(s,{l:'ben',r:'cal',lt:['Got the key.'],rt:['I\'ll wait.'],mid:cyl(0,10,150,130,'bg')+tx(0,8,'EQ-1001',20,'ink','middle')+tx(0,36,'one row',16,'soft','middle')+key(-112,20)+ln(-92,24,-76,24)})},
html:`
${step(1,'Each copy asks only itself')}
<p>In Challenge 9, two copies of the program confirmed the same drill to two people, in 100 of 100 rounds. Both had looked into their own file, and both files were right about what they contained.</p>
<p>The question they need to answer is: "Is there <i>any</i> booking for this time?" Only a place that holds all bookings can answer that. And the answer has to stay right even when one of the copies stops in the middle of its work.</p>

${step(2,'One place is necessary, and not enough')}
<p>So the files go away, and all copies ask one database on a machine of its own. Is that enough? Think of Challenge 3. There, all threads shared one memory, and Ben and Cal still got the same drill, because two of them read "free" at the same moment.</p>
<p>The same can happen here. Copy a and copy c both ask the database, both read "free", and both write. <b>Sharing the data brings the race back, and now it runs between machines.</b> A lock in the memory of a copy can't stop it, because the other copy never sees that lock.</p>

${step(3,'Where the lock should live')}
${options({q:'How to keep two copies apart',rows:[['Lock the whole database for each change','Simple and safe.','Everybody waits for everybody, across all copies. More copies would bring nothing.'],['Lock the one row of the item','People wait only for others who want the same item.','Every place in the program has to remember to take the lock.'],['A rule in the database that refuses overlaps','It can\'t be forgotten, whoever writes.','It speaks only at the end, and all it says is "error". It can\'t offer the next free time.']],pick:[1,2],why:'The row lock does the daily work, and I added the rule as a second line of defense. The lock gives a good answer. The rule gives certainty when somebody forgets the lock. Having both costs one extra check per booking, which is cheap compared to a drill that is promised twice. If nobody needed a helpful answer, the rule alone would do.'})}

${step(4,'One database, and one row to hold')}
<p>A <dfn>database server</dfn> is a program on its own machine that others talk to over the network. I used PostgreSQL. Bookings, sessions, request tags and the numbering of items all live there now, which repairs the whole list from Challenge 9. The copies themselves no longer remember anything important, so I can start three as easily as two.</p>
<p>In front of them stands a small program that knows no rules. It takes each request and passes it to the next copy. I call it the <b>front door</b>. The usual name is <dfn>load balancer</dfn>.</p>
${fig('pic','')}

<h3>Holding the row</h3>
<p>Every decision about the drill concerns one row in the database, the row of EQ-1001. So the rule is: <b>whoever wants to decide about an item takes hold of its row first.</b> The database gives the row to one transaction at a time and lets others wait until it ends. This is a <dfn>row lock</dfn>.</p>
${fig('row','')}
<p>Cal waits a few milliseconds, then reads, and sees Ben's booking. He gets a good answer: taken, free again at 5:30. People who want the tent don't wait at all, because that's a different row. The small lock per item from Challenge 3 is back.</p>
${like('It works like one booking book for all desks','All reception desks of a hotel phone one office that keeps the only book.',[['The book','The shared database'],['The clerk keeps a finger on the line for room 12','The row lock'],['Another desk asks for room 12 and stays on the phone','A copy waits for the row']],'If a desk goes silent on the phone, the clerk soon hangs up. A database keeps waiting for a silent copy until a time limit that you have to set yourself.')}

<h3>The rule in the table</h3>
<p>The lock works as long as every part of the program takes it. Next year somebody adds a feature or repairs something by hand, and forgets. So the table itself also has a rule: two confirmed bookings of one item may never overlap. The database checks it for every row, whoever writes it. Such a rule is a <dfn>constraint</dfn>.</p>
${fig('both','')}

<h3>When a copy dies or freezes</h3>
<p>If a copy dies while it holds the row, the database notices the broken connection. It undoes everything that wasn't committed and frees the row. In my test, the next person had the drill in less than half a second.</p>
<p>A <i>frozen</i> copy is harder, because its connection is still there. So the database ends any transaction that stays silent for too long.</p>
${fig('kill','')}
<p>Look at the second case. The front door can't know whether the dead copy had already saved something. That's the lost answer from Challenge 4, and the request tag solves it here too. The front door simply asks another copy with the same tag.</p>
${sys('10')}

${step(5,'The failing test, once more')}
<p>I ran the test from Challenge 9 again: many rounds, the same drill, several people at once. This time I also killed copies in the middle, froze them, and restarted the database.</p>
${fig('','How often was the drill promised twice?',bars([['Two copies, two files',100,'in 100 of 100 rounds'],['Three copies, one database',0,'never','good']],100),'Measured. The second row stands for 400 rounds with each kind of trouble, with exactly one winner every time.')}
<p>I also tested the lock and the constraint separately, each with the other one switched off. Either one alone prevents the double booking.</p>

${step(6,'Every question is now a journey')}
<p>A file on your own disk is close. A database on another machine is a journey away for every question, and any message on the way can get lost.</p>
<p>There's also only one of it. If it stops, no copy can say yes. All of them answer: "ResourceHub cannot reach its data. Try again: nothing is done twice." A copy could guess instead. I decided against that, because <b>no answer is better than a wrong one.</b></p>
<p>One thing is still separate in each copy: its cache. Ana renames her drill. Cal reloads the page three times and reads the new name, the old one, and the new one again.</p>
${keep(['Copies that remember nothing can be added, stopped and replaced at any time.','The lock has to be where all of them pass. Here that is one row.','Let the database refuse what must never happen, even if your program is perfect.','A lock needs a time limit, in case its holder goes silent.'])}`,
init(){
flow('pic',{t:'One address, three copies, one truth',h:290,alt:'Ben and Cal reach a door. It passes requests to copies a, b and c, and all of them ask one database.',nodes:{b:[5,80,'ben'],c:[5,200,'cal'],d:[31,140,'the door','',"new",96],x:[62,50,'copy a','',null,92],y:[62,140,'copy b','',null,92],z:[62,230,'copy c','',"new",92],p:[93,140,'database','',"new",100]},links:[['b','d','ben'],['c','d','cal'],['d','x'],['d','y'],['d','z'],['x','p'],['y','p'],['z','p']],plays:[['Ben asks',['b','d','x','p','x','d','b'],'Ben\'s request happens to land at copy a.'],['Cal asks',['c','d','z','p','z','d','c'],'Cal lands at copy c. It asks the same database, so it knows about Ben.'],['Ben asks again',['b','d','y','p','y','d','b'],'This time it is copy b. It has never seen Ben, but the database knows that he is signed in.']]});
const P=[{n:'Take the row EQ-1001',s:'has the row',can:S=>S.k==null,do:(S,i)=>S.k=i},{...chk,n:'Is it free?'},{...chg},{n:'Commit, and let go',s:'commits',do:S=>S.k=null}];
game($('row'),{title:'Copy a works for Ben, copy c for Cal',names:nm2,head:['Copy a, for Ben','Copy c, for Cal'],btn:['b','c'],many:1,init:()=>({k:null,book:[],ok:[]}),progs:[P,P],show:S=>chips([['row EQ-1001: '+(S.k==null?'nobody has it':'held for '+nm2[S.k]),S.k==null?'':'y'],['Saturday: '+(S.book.join(', ')||'free'),S.book.length?'g':'']]),bad:S=>S.book.length>1,end:endB,wait:i=>`${nm2[i]}'s copy waits in the database until the row is free.`});
pick('both',{t:'Ben has the drill. Cal\'s request comes at the same moment.',opts:[['Neither',chips([['Cal\'s copy sees: free','r'],['writes Cal\'s booking','r'],['two bookings','r']]),'The race of Challenge 3, between two machines.','bad'],['Only the lock',chips([['Cal waits','y'],['sees Ben\'s booking','g'],['"Taken. Free again at 5:30."','g']]),'A good answer, as long as nobody forgets to take the lock.','good'],['Only the constraint',chips([['Cal\'s copy sees: free','r'],['writes Cal\'s booking',''],['the database refuses the row','g']]),'Safe, but the copy has done all the work for nothing, and gets an error where it wanted a reason.',''],['Both',chips([['Cal waits','y'],['sees Ben\'s booking','g'],['"Taken. Free again at 5:30."','g'],['and whoever forgets the lock is refused','g']]),'A good answer in daily life, and certainty in an accident.','good']],at:0});
pick('kill',{t:'Ben\'s request is at copy b when something happens to it',opts:[['Killed before the commit',chips([['copy b dies','r'],['the database undoes the rest','y'],['the door asks copy c','g'],['Ben: "Confirmed"','g']]),'Ben notices nothing. Perhaps it took a moment longer.','good'],['Killed after the commit',chips([['saved','g'],['copy b dies','r'],['the door asks copy c, same tag','y'],['c finds the first answer','g']]),'Nothing is done twice. The tag was saved in the same commit as the booking.','good'],['Frozen',chips([['copy b holds the row and is silent','r'],['after 2 seconds the database ends it','y'],['the row is free','g']]),'Others wait for a few seconds. When b wakes up, it can\'t save anything anymore.',''],['The database stops',chips([['no copy can ask','r'],['"Try again: nothing is done twice."','y']]),'Nobody gets a yes until it is back. There is only one of it.','bad']]});
}};
