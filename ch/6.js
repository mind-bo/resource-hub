CH['6']={alt:'Ben and Cal look at a sticky note that says drill, free. Behind it stands a tall shelf of folders.',
hero(s){scene(s,{l:'ben',r:'cal',lt:['Anything free?'],rt:['Anything free?'],mid:box(-120,-80,130,168)+[0,1,2,3].map(i=>[0,1,2,3,4,5].map(k=>`<rect x="${-112+k*20}" y="${-72+i*40}" width="15" height="32" fill="${V(['ben','cal','line','ana','soft'][(i*2+k)%5])}" stroke="${V('ink')}" stroke-width="2"/>`).join('')+ln(-120,-38+i*40,10,-38+i*40)).join('')+`<g transform="translate(74 4) rotate(5)"><rect x="-48" y="-48" width="100" height="96" fill="${V('bg')}" stroke="${V('ink')}" stroke-width="2.6"/>${tx(2,-14,'10:00:01',14,'soft','middle')}${tx(2,10,'drill: free',17,'good','middle')}${tx(2,34,'tent: out',17,'bad','middle')}</g>`})},
html:`
${step(1,'Twenty neighbors, and no answers')}
<p>The app is correct and survives a crash. To find out how fast it is, I wrote a script that plays twenty neighbors who click around for a minute. The catalog has 1,000 items, and the script notes how long each answer takes.</p>
<p>In that minute, <b>not one search was answered</b>. At the end, all twenty people were still waiting.</p>

${step(2,'The same list, made twenty times')}
<p>One search alone takes 0.37 seconds. That's not fast, but it doesn't explain a whole minute. So I measured two searches at once, and then four.</p>
${fig('','How long a search takes if several run at the same time',bars([['One alone',.37,'0.37 seconds'],['Two at once',4,'4 seconds'],['Four at once',43,'43 seconds']],43),'Measured with 1,000 items.')}
<p>Four at once take a hundred times as long as one. A search opens every item, one after the other, to see whether it's free. That's thousands of small reads from the file. After each read, the thread has to wait for its turn again, because Python runs only one thread at a time (Challenge 3). If another search is busy, that can take a few milliseconds. Thousands of short waits add up to those 43 seconds.</p>
<p>I wouldn't have guessed that, and that's why this chapter starts with a measurement. <b>If you guess what is slow, you'll repair the wrong thing.</b></p>
<p>There's also waste. All twenty people open the front page first, and all of them need the same list. The program opens 1,000 items, makes the list, sends it, throws it away, and starts again for the next person.</p>

${step(3,'Work faster, or work less often')}
${options({q:'How to answer twenty people who ask the same',rows:[['Buy a faster computer','No change in the program.','A few times faster at best. Four searches at once would still take far too long.'],['Make the search itself cheaper','Every search gets better, even a rare one.','The way the program looks for items has to be rebuilt.'],['Keep the finished answer and hand it out again','The work is done once for everybody who asks the same.','There are now two copies of the truth, and one of them may be old.']],pick:2,why:'Keeping the answer, because nearly everybody asks for the same few pages, and it\'s a small change. It trades memory and a few seconds of age for speed. If everybody searched for something different, the second option would win. It\'s needed too, and the next chapter takes it.'})}

${step(4,'Keep the answer, and know when to drop it')}
<p>When a list has been made, the program keeps it in memory with a note of the time. The next person gets the kept copy. This is a <dfn>cache</dfn>: a second copy of something, in a place where you can reach it faster. If the answer is there, that's a <dfn>hit</dfn>. If not, it's a <dfn>miss</dfn>, and somebody has to do the work.</p>
${like('It works like a note on the fridge','You look up the bus times once and write them on a note, so that you don\'t have to look them up every day.',[['The timetable','The database file'],['The note','The cache'],['The timetable changes, and the note is wrong','An old answer in the cache']],'You\'d notice a wrong note when you miss the bus, and you\'d replace it. A cache never notices anything. It hands out the old answer until somebody removes it or its time is up.')}

<h3>An old answer may be shown, but never decides</h3>
<p>Cal looks at a list that's three seconds old. It shows the drill as free, but Ben has just borrowed it. Cal presses "Borrow now".</p>
<p>Nothing bad happens. The desk decides from the file, as always, and has never heard of the cache. Cal is told that the drill is taken and when it's free next. The old list cost him one click. <b>This rule holds from here to the last chapter: the cache never decides.</b></p>
<p>The cache also holds only <b>what a stranger may see</b>. Ben sees Ana's address and his pickup code on the drill's page, and Cal doesn't. If Ben's page were kept, Cal might get it. So the pages of people who are part of a loan are never kept.</p>

<h3>Two ways to go bad</h3>
<p><b>Somebody changed something.</b> Ben borrows the drill, so every list that contains it is wrong. The program knows about this, because it saved the change itself. Right after the commit, it removes the drill's page and all lists.</p>
<p><b>Only time has passed.</b> At 2:30 PM Ben's pickup time runs out, and the drill is free. Nobody saved anything, so nobody removes anything. For this case, each answer expires by itself after five seconds. That's its <dfn>time to live</dfn>.</p>
${fig('age','')}
<p>You need both. With removal alone, the 2:30 case would stay wrong until something else changes. With the five seconds alone, Ana would list a saw, not see it, and list it again.</p>

<h3>The slow reader</h3>
<p>"Remove it after a change" has a hole. Dee, another neighbor, opens the list, and her thread is slow. Ben borrows the drill at the same time. Look for the bad order.</p>
${fig('slow','')}
<p>Dee reads, Ben saves and removes, and <i>then</i> Dee's thread stores its list. It puts back exactly what Ben has just removed. This is a race again, with a gap between reading and storing.</p>
<p>A lock around both would close it, but then everybody who borrows something would wait for slow readers. There's a cheaper way. The program counts its changes. Dee's thread notes the number before it reads. At the end it compares the number and stores the list in one step, under a small lock, so there's no new gap. If the number has moved, she still gets her list, but it isn't kept.</p>
${fig('cured','')}

<h3>Twenty people miss at once</h3>
<p>When the front page expires, twenty people ask for it in the same moment. All of them find nothing, and all of them start to work. This is a <dfn>cache stampede</dfn>. The cure is that <b>one person's request does the work, and the others wait for the result.</b></p>
<p>I went further and let only one search run at a time, even for different questions. Two searches, one after the other, took 0.7 seconds. Both at once took 4. Remember this rule, because it causes trouble in Challenge 8.</p>
${sys('6')}

${step(5,'The same twenty neighbors')}
<p>I ran the same script again, with a change every 10 seconds. Before, no search was answered.</p>
${fig('','The front page, for 20 people',bars([['Half of the answers came within',9,'9 ms','good'],['95 of 100 came within',2504,'2.5 seconds']],2504),'Measured.')}
<p>The two numbers describe two different things. The first is a hit. The second is a miss, and a miss still opens every item in the catalog.</p>

${step(6,'What a second copy costs')}
<p>The price of a cache is memory, answers that may be five seconds old, and code that has to know what to remove after every change. I pay it because a person who browses doesn't notice five seconds.</p>
<p>What a cache can't do is make the slowest case faster. <b>If the misses are too slow, more cache is the wrong answer.</b> These measurements used 1,000 items. The goal is 100,000, and there a miss opens a hundred times as many.</p>
${keep(['Measure first. What is slow is rarely what you suspected.','A cache may be old, and it may vanish. It must never decide.','Remove what changed, and let the rest expire.','A slow reader can put back what you have removed. Count the changes, and check the count before you keep something.'])}`,
init(){
slide('age',{t:'The list was kept at 10:00:01, and the drill becomes free at 10:00:03',min:0,max:8,step:1,at:1,label:v=>`Cal looks at 10:00:0${1+v}`,html:v=>cards([['In the file',v>=2?'the drill is free':'the drill is Ben\'s'],['In the cache',v<5?'"the drill is Ben\'s"':'too old, make a new one',v<5?(v>=2?'r':'g'):'y'],['Cal reads',v<2||v<5?'the drill is Ben\'s':'the drill is free',v<5&&v>=2?'r':'g']]),say:v=>v<2?['The kept answer is right.','good']:v<5?[`The kept answer is wrong, and it will stay wrong for ${5-v} more second${v==4?'':'s'}.`,'bad']:['Five seconds are over. The answer is made again, and it is right.','good'],cap:'The time to live is a promise about the worst case.'});
const rd=(n)=>({n,s:S=>S.file?'reads: Ben has it':'reads: free',do:S=>S.dee=S.file}),sv={n:'Borrow the drill, commit',s:'drill borrowed',do:S=>{S.file=1}},th=(c)=>({n:c?'Throw away, count up':'Throw the list away',s:'throws away',do:S=>{S.cache=null;S.n++}});
const base={names:['Dee','Ben'],let:['D','B'],btn:['d','b'],cls:'db',show:S=>chips([['the file: '+(S.file?'Ben has the drill':'free'),''],['the cache: '+(S.cache==null?'empty':S.cache?'Ben has the drill':'free'),S.cache==null?'':S.cache==S.file?'g':'r'],...(S.cnt?[['changes: '+S.n,'y']]:[])]),bad:S=>S.cache!=null&&S.cache!=S.file,end:S=>S.cache==null?['The cache is empty. The next person gets a fresh list.','good']:S.cache==S.file?['The cache is right.','good']:['The drill is Ben\'s, and the cache tells everybody that it is free.','bad']};
game($('slow'),{...base,title:'Dee reads the list. Ben borrows the drill.',init:()=>({file:0,cache:null,n:7}),progs:[[rd('Read the list'),{n:'Keep it in the cache',s:'keeps it',do:S=>S.cache=S.dee}],[sv,th()]],pre:[0]});
game($('cured'),{...base,title:'The same, but Dee remembers a number',init:()=>({file:0,cache:null,n:7,cnt:1}),progs:[[{n:'Note the number',s:S=>'notes '+S.n,do:S=>S.was=S.n},rd('Read the list'),{n:'Keep it, if the number is the same',s:S=>S.n==S.was?'keeps it':'does not keep it',do:S=>{if(S.n==S.was)S.cache=S.dee}}],[sv,th(1)]],many:1,tally:n=>[`1,000 orders, and ${n} times an old list in the cache.`,'good'],pre:[0,0]});
}};
