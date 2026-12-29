CH['13']={alt:'A town map cut into two halves, with drill on one side and kayak on the other.',
hero(s){scene(s,{l:'ana',r:'ben',lt:['The drill is here.'],rt:['And the kayak?'],mid:box(-122,-66,112,140)+box(10,-66,112,140)+tx(-66,-38,'shard 1',17,'soft','middle')+tx(66,-38,'shard 2',17,'soft','middle')+[['kayak','tent','saw'],['drill','ladder','stove']].map((L,k)=>L.map((t,i)=>tx(k?66:-66,-6+i*28,t,18,t=='drill'?'ana':'ink','middle')).join('')).join('')+`<path d="M0 -84V92" stroke="${V('bad')}" stroke-width="3" stroke-dasharray="9 7"/>`})},
html:`
${step(1,'One database has to save every booking')}
<p>Replicas took over the searches. But every booking still goes through the one main database, and each replica has to repeat every one of them. If there were thousands of bookings per second, more replicas would only repeat more.</p>
<p>To be honest: <b>ResourceHub doesn't need this chapter.</b> The catalog of 100,000 items fits into the memory of one ordinary machine, and that machine is far from busy. I built it because it was the best way to understand it. So imagine a ResourceHub for a whole country.</p>

${step(2,'Writing can\'t be copied, only divided')}
<p>Reading can be shared by making copies, because every copy can answer the same question. Writing can't. A change has to arrive at every copy, so each additional copy adds work.</p>
<p>The only way to write less per machine is that each machine is responsible for <i>fewer things</i>. Some items live in one database, some in another. Each part is called a <dfn>shard</dfn>.</p>
<p>That creates a danger. If one booking had to change something in both databases, there would be no common commit, and half-saved bookings would be back.</p>

${step(3,'Divide or not, and where to cut')}
${options({q:'What to do when one database can\'t save fast enough',rows:[['Buy a larger machine','One evening of work, and the program stays the same.','It costs more each month, and at some point there\'s no larger one.'],['Cut by person','Everything that Ben does is in one place.','A booking concerns Ben and Ana\'s drill. If they live in different parts, it needs two commits.'],['Cut by item','Every booking stays inside one database.','Lists have to ask all parts and merge the answers.']],pick:2,why:'For the real app, the larger machine wins clearly. For a ResourceHub that has outgrown every machine, cut by item. A booking is the promise that must not go wrong, so it should stay in one commit. Lists get harder, but a list can be repeated.'})}
<p>This works because of a decision from Challenge 1: <b>each item is decided on its own.</b> The drill's calendar, bookings, loans and request tags all go to the same shard, and everything built so far works there without a change. People don't fit this cut, because Ben deals with items in both shards. So members get a small database of their own.</p>

${step(4,'Buckets between items and shards')}
<p>Which item goes where? The simplest rule is to divide its number by the number of shards and look at the remainder. Even numbers go to one shard, odd numbers to the other. Now a third shard arrives.</p>
${fig('mod','')}
<p>With the simple rule, two of three items have to move, and many of them only change places between the two old shards. So I put a step in between. There are 1,000 <b>buckets</b>. The last three digits of an item's number give its bucket, and that never changes. A small table says which shard has which bucket. When a third shard comes, it takes over a third of the buckets, and only those move.</p>
${like('It works like a library with two buildings','Books stay on their shelves, and a sign says which shelf is in which building.',[['A book belongs to one shelf','An item belongs to one bucket'],['The sign at the entrance','The table of buckets'],['A whole shelf moves to the new building','A bucket moves to the new shard']],'A library can close a shelf for a whole day. Here a bucket may be closed for less than a second, and the move has to survive a crash halfway.')}

<h3>The shard has the last word</h3>
<p>Each copy of the program remembers the table, and what it remembers may be old. A copy might believe that bucket 1 is still in shard 2, although it moved a minute ago. If it booked there, the drill would have bookings in two places.</p>
<p>So every booking starts with a question to the shard, inside the same transaction: "Is bucket 1 yours?" If not, the copy leaves without changing anything and finds out where the bucket is now. An old memory costs a detour, never a wrong booking.</p>

<h3>Moving a bucket while people use it</h3>
<p>Bucket 1 has to move from shard 2 to shard 1. The two databases have no common commit (Challenge 18 shows what it costs to force one), and the program that moves it may die at any point. So <b>one of the two commits has to be the one that counts</b>, and I chose the one in the old shard. Stop the move wherever you like:</p>
${fig('move','')}
<p>For a short moment, nobody owns the bucket, and its items have to wait. The other order would also be possible: the new shard takes it first, and then the old one gives it away. Then for a moment <i>both</i> would own it. "Nobody" means a short wait. "Both" means a drill that's promised twice.</p>

<h3>Lists have to ask everybody</h3>
<p>"All drills" can be in both shards, so the program asks both and merges the answers. The places from Challenge 7 make that easy, because "after EQ-1004" means the same everywhere.</p>
<p>But a bucket may move at just this moment. Shard 1 answers "I don't have it yet", and a little later shard 2 answers "I don't have it anymore". Both are right, and the drill is missing. So each shard also says which buckets it had when it answered. If all 1,000 are there exactly once, the list is complete. If not, the program asks again.</p>
${sys('13')}

${step(5,'Moving buckets, and losing a shard')}
<p>I moved buckets while people were booking, and measured how long an item had to wait.</p>
${fig('','How long do people have to wait when a bucket moves?',bars([['64 large buckets',5,'5 seconds'],['1,000 small buckets',.6,'0.6 seconds','good']],5),'Measured with 100,000 items. I had 64 buckets at first. Smaller ones move faster.')}
<p>I also tested lists while a bucket moved back and forth. Without the check for complete buckets, 85 of 300 lists were wrong. With it, the same test passes.</p>
<p>Then I stopped one shard. An accident that used to affect everybody now affects half of the items:</p>
${fig('down','')}
<p>The list has to admit that something is missing. <b>An incomplete list that doesn't say so is wrong.</b></p>

${step(6,'Every later day gets harder')}
<p>Two shards, two replicas and a members' database are five databases instead of two. Every list asks two places. A rule that concerns two items, or one person across all items, no longer has a place where it can be checked. Challenge 18 pays for that.</p>
<p>In return, bookings can grow with the number of machines. If you don't need that, don't divide.</p>
<p>The next problem looks much smaller. Ana says yes to Ben, and Ben doesn't notice, because he isn't looking at the app. He'd like an email. That sounds like two lines of code.</p>
${keep(['Divide only when you must. A larger machine is often the better answer.','Cut where nothing has to be decided together.','Put a step in between: things belong to buckets, and buckets belong to shards.','Two databases don\'t share a commit. Choose the one commit that counts, and prefer "nobody" to "both".'])}`,
init(){
const grid2=(f,g)=>`<div style="display:grid;grid-template-columns:repeat(10,1fr);gap:4px">${Array.from({length:30},(_,i)=>{const n=i+1,a=f(n),b=g(n),m=a!=b;return `<span style="text-align:center;font:600 14px/30px var(--hand);border-radius:6px;border:2px ${m?'solid':'dashed'} ${V(m?'ink':'line')};background:${m?V('key'):'transparent'};color:${m?'#1b1b1b':V('soft')}">${b}</span>`}).join('')}</div>`;
pick('mod',{t:'30 items on two shards, and a third shard comes',opts:[['By remainder',()=>grid2(n=>n%2+1,n=>n%3+1),'20 of 30 have to move.','bad'],['By bucket',()=>grid2(n=>n%2+1,n=>n%3==0?3:n%2+1),'10 of 30 have to move, all of them into the new shard.','good']],cap:'Each box is an item, and the number is its shard afterwards. Yellow ones have to move. With 1,000 buckets it is the same: 333 of them move.'});
cut('move',{t:'Bucket 1 moves from shard 2 to shard 1',from:1,steps:[['','Lock the bucket. New bookings for it wait'],['','Copy its rows to shard 1, into a corner where nobody looks'],['','Shard 2 deletes its rows and notes "given to 1". Commit'],['','Shard 1 puts the rows in place and owns the bucket. Commit'],['','Shard 2 forgets the note']],end:k=>[cards([['Shard 2',k<3?'owns bucket 1':'has given it away',k<3?'g':''],['Shard 1',k<2?'knows nothing':k<4?'has a copy in the corner':'owns bucket 1',k>=4?'g':'']]),k<3?'Shard 2 still owns it. Nothing has happened, and the copy in the corner is thrown away next time.':k==3?'Nobody owns it. Its items wait, until the mover is started again and finishes.':'Shard 1 owns it. Only a bit of tidying up is left.',k==3?'soft':'good'],cap:'The third step is the one that counts. There is no moment at which both own the bucket.'});
pick('down',{t:'Shard 2 stops. The drill lives there, the kayak doesn\'t',opts:[['Borrow the kayak',chips([['Confirmed','g']]),'Shard 1 doesn\'t even notice.','good'],['Borrow the drill',chips([['"Cannot reach its data. Try again."','y']]),'It has to wait. A guess would be worse.','bad'],['Search',chips([['kayak','g'],['tent','g'],['saw','g'],['drill','f'],['"Some items cannot be reached right now."','y']]),'Half a list, and it says so.','']]});
}};
