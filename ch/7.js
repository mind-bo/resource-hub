CH['7']={alt:'A paper roll with item numbers runs across the scene. Cal holds a finger at one line.',
hero(s){scene(s,{l:'cal',r:'ana',lt:['Where was I?'],rt:['I just added one!'],mid:`<path d="M-70 -80h140v176q-18 12 -35 0t-35 0t-35 0t-35 0z" fill="${V('bg')}" stroke="${V('ink')}" stroke-width="2.6"/>`+['17  ladder','18  kayak','19  camera','20  stove','21  projector','22  saw'].map((t,i)=>tx(-54,-54+i*27,t,17,i==3?'cal':'ink')).join('')+ln(-60,34,58,34,'cal',3)})},
html:`
${step(1,'Thirty seconds for one page')}
<p>The goal for ResourceHub is 100,000 items and a million past bookings. I made up a catalog of that size, started the app from the last chapter, and opened the front page.</p>
<p>It took <b>30 seconds</b>. The answer was a list of 98,400 items, which nobody would read and no phone could show. The sweep, which should go around every 10 seconds, needed 95 for one round.</p>
<p>The cache can't help. It makes the second visit fast, and here the first one takes half a minute.</p>

${step(2,'The program opens everything')}
<p>To answer "what's free?", the program opens each item, applies its deadlines, and looks at its calendar. With 100,000 items, it does that 100,000 times, even though a page shows only 20 lines.</p>
<p>So two things have to change. The answer must be <b>one page</b> and not the whole list. And <b>the database has to find the right lines</b>, so that the program never opens an item that isn't on the page.</p>

${step(3,'Page two: count, or remember your place')}
<p>There are two ways to ask for page 2. You can say "skip the first 20 lines and give me 20", or "give me the 20 lines after the last one I saw". They sound the same. Here is a small catalog with four lines per page. Cal has read page 1, and something changes before he asks for page 2.</p>
${fig('page','')}
${options({q:'How to ask for the next page',rows:[['By number: skip, then read','You can jump straight to page 500.','Lines repeat or go missing when the list changes, and later pages get slower.'],['By place: what comes after this line?','Nothing repeats, nothing goes missing, and every page is equally fast.','You can only go forward from where you are.']],pick:1,why:'By place. The app has a "Show more" button, and nobody asks for page 500. For a printed catalog with page numbers, counting would be right, because the list no longer changes.'})}
<p>Counting goes wrong because it starts at the top, and the top moves. When an item above is removed, Cal never sees the kayak, and he doesn't even know. The line he remembers is his <dfn>place</dfn>. Elsewhere it's called a cursor, and the method keyset pagination.</p>
<p>Counting is also more work than it looks. To skip 19,980 lines, the database has to find them first and then throw them away.</p>
${fig('deep','')}

${step(4,'A sorted list leads straight to the line')}
<p>"What comes after EQ-1004?" is only fast if the database can go straight to EQ-1004. It does that with a second list that is <i>sorted</i>.</p>
<p>In a sorted list you don't have to read. You look in the middle, see whether you're too far, and halve what's left. For 100,000 entries, that takes 17 steps.</p>
${fig('halve','')}
<p>Such a list is an <dfn>index</dfn>: a sorted copy of one or a few columns, with a pointer to the full row.</p>
${like('It works like the index of a book','You want to read about "drills", so you look at the back and don\'t leaf through every page.',[['The alphabetical list at the back','A sorted copy of one column'],['The page number','The pointer to the row'],['A book can have one index for names and one for places','Each index answers one kind of question']],'A book never changes after printing. A database does, and every change has to update every index as well. So each index makes reading faster and writing slower.')}
<p>I made six, one for each question that the app really asks. If one is missing, the answers are still right and only slow, so an ordinary test won't notice.</p>

<h3>The database knows only what was written down</h3>
<p>Now there's a new trap. It's 2:31 PM. Ben should have collected the drill by 2:30, and he didn't come. Until now, a search opened the item, the deadline was applied, and the drill was free. But the program doesn't open items anymore. It asks the database, and there the row still says: R-1, Ben, Confirmed.</p>
${fig('time','')}
<p>So the time has to be part of the question. "Is there a confirmed booking <i>that can still be collected</i>?" gives the right answer even if the row is out of date.</p>

<h3>An alarm time on each item</h3>
<p>The sweep opened 100,000 items to find the three on which something was due. But the desk already knows when each item needs attention next. So it writes that time on the item: <i>look at me on Saturday at 2:30 PM</i>. The sweep now asks one question, "whose time has come?", and an index answers it. When nothing is due, that takes about 0.01 milliseconds instead of 95 seconds.</p>
${sys('7')}

${step(5,'A hundred times more items, and faster')}
<p>I repeated the test with twenty people, now with 100,000 items in place of 1,000.</p>
${fig('','20 people, for a minute. 95 of 100 answers came within:',bars([['The front page before, with 1,000 items',1108,'1,108 ms'],['The front page now, with 100,000 items',4,'4 ms','good'],['A search for a rare word now, with 100,000 items',36,'36 ms','good']],1108),'Measured on the same computer. The people click on more kinds of pages than in Challenge 6, so the first number differs from the one there.')}
<p>The second test compares two versions of a rule. "The pickup time is over" is now written twice, once in the desk and once in the question to the database, and two versions can drift apart. So a test makes up random catalogs, asks both ways, and compares the answers. <b>If a rule has to exist twice, let a test compare the two.</b></p>

${step(6,'Six more lists to keep in order')}
<p>The price is paid by every change, which now updates up to six indexes, and by me, because the deadline rule lives in two places. Reading happens far more often than writing here, so it's a good trade.</p>
<p>One question is still slow: "what is free at this time?" when <i>nothing</i> is. If many items are free, the database stops after 20. If none is, it has to check them all before it can say so. That one waits until Challenge 17.</p>
<p>And there's a new kind of problem. Everything is fast, and then Ben calls: "I pressed the button, and it said 'No answer'. What happened?" The program can't tell me.</p>
${keep(['Remember your place, not your number. "After EQ-1004" is right even when the list changes.','An index prepares the answer to one kind of question, and every change pays for it.','A database knows what was written down. If time changes the truth, put the time into the question.','A cache makes the second visit fast. An index makes the first one fast.'])}`,
init(){
{let by=0,ch=0;const el=$('page'),A=['drill','tent','camera','ladder','kayak','stove'].map((n,i)=>[1001+i,n]);const d=()=>{let L=A.slice();if(ch==1)L.splice(2,0,[1007,'saw']);if(ch==2)L=L.filter(x=>x[1]!='tent');const p2=by?L.slice(L.findIndex(x=>x[1]=='ladder')+1):L.slice(4),seen=A.slice(0,4).map(x=>x[1]),names=p2.map(x=>x[1]);const miss=['kayak','stove'].filter(n=>!names.includes(n)),rep=names.filter(n=>seen.includes(n));
el.innerHTML=`<p class="t">What does Cal see on page 2?</p><div class="row" role="group" aria-label="How to ask"><button data-by="0" aria-pressed="${!by}">by number: "skip 4"</button><button data-by="1" aria-pressed="${!!by}">by place: "after the ladder"</button></div><div class="row" role="group" aria-label="What happens"><button data-ch="0" aria-pressed="${ch==0}">nothing happens</button><button data-ch="1" aria-pressed="${ch==1}">Ana adds a saw</button><button data-ch="2" aria-pressed="${ch==2}">the tent is removed</button></div><p style="margin:12px 0 6px" class="soft">Cal has read page 1:</p>${chips(seen.map(n=>[n,'C']))}<p style="margin:12px 0 6px" class="soft">The list now, with page 2 in green:</p>${chips(L.map(x=>[x[1],p2.includes(x)?(rep.includes(x[1])?'r':'g'):x[1]=='saw'?'y':'']))}<p class="say ${rep.length||miss.length?'bad':'good'}" aria-live="polite">${rep.length?`He sees the ${rep[0]} a second time.`:miss.length?`He never sees the ${miss[0]}, and he does not know it.`:ch==1&&by?'Nothing twice, nothing missing. He will find the saw when he starts again from the top.':'Nothing twice, nothing missing.'}</p>`;el.querySelectorAll('button').forEach(b=>b.onclick=()=>{const k=b.dataset.by!=null?'by':'ch',v=b.dataset[k];k=='by'?by=+v:ch=+v;d();el.querySelector(`[data-${k}="${v}"]`).focus()})};d()}
slide('deep',{t:'How many lines does the database touch?',min:1,max:1000,at:1000,label:v=>`Page ${v.toLocaleString('en')}`,html:v=>bars([['By number: skip, then read 20',v*20,`${(v*20).toLocaleString('en')} lines`],['By place: read 20',20,'20 lines','good']],20000),say:v=>v>900?['On the real catalog, page 1,000 took 88 ms by number and 0.08 ms by place.','bad']:v<20?['Near the top, nobody notices the difference.','soft']:[`${((v-1)*20).toLocaleString('en')} lines are found and thrown away.`,'']});
{let lo=0,hi=100000,n=0,t=70423;const el=$('halve');const d=m=>{el.innerHTML=`<p class="t">Find entry 70,423 in a sorted list of 100,000</p><div style="height:26px;background:${V('line')};border-radius:6px;position:relative"><div style="position:absolute;top:0;bottom:0;left:${lo/1e3}%;width:max(3px,${(hi-lo)/1e3}%);background:${V('key')};border:2px solid ${V('ink')};border-radius:6px;transition:left .4s,width .4s"></div></div><div class="row"><button ${hi-lo<=1?'disabled':''}>Look in the middle</button><button>Start over</button></div><p class="say ${hi-lo<=1?'good':''}" aria-live="polite">${m||'It can be anywhere.'}</p>`;const B=el.querySelectorAll('button');B[0].onclick=()=>{const c=Math.floor((lo+hi)/2);n++;const big=t>=c;big?lo=c:hi=c;d(hi-lo<=1?`Found, after ${n} looks.`:`Look ${n}: ${c.toLocaleString('en')} is too ${big?'low':'high'}. ${(hi-lo).toLocaleString('en')} entries are left.`);el.querySelector('button').focus()};B[1].onclick=()=>{lo=0;hi=1e5;n=0;d()}};d()}
pick('time',{t:'2:31 PM. The row says: "R-1, Ben, Confirmed, collect until 2:30 PM"',opts:[['"Is there a confirmed booking?"',chips([['the row says Confirmed',''],['so the drill is taken','r']]),'Wrong. Cal is told that the drill is taken, until somebody opens it.','bad'],['"...that can still be collected?"',chips([['the row says Confirmed',''],['2:30 is over','y'],['so the drill is free','g']]),'Right, although nobody has updated the row.','good']]});
}};
