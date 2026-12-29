CH['11']={alt:'Cal looks at three signs with different names for the same drill.',
hero(s){scene(s,{l:'cal',r:'ana',lm:'oh',lt:['Which is it?'],rt:['I renamed it!'],mid:[['a','Hammer drill','good'],['b','Drill','bad'],['c','Drill','bad']].map(([n,t,c],i)=>box(-86,-72+i*54,172,44,c)+tx(-72,-44+i*54,n,16,'soft')+tx(12,-44+i*54,t,18,c,'middle')).join('')})},
html:`
${step(1,'New name, old name, new name')}
<p>Ana gives her drill a better name: "Hammer drill". Her request lands at copy a, which saves the name in the database and removes the old page from its cache.</p>
<p>Copies b and c don't hear about it. Cal reloads the page a few times, and the front door may send him to any of the three:</p>
${fig('three','')}
<p>Nobody books anything wrong because of this, since the cache never decides. But people stop trusting a page that jumps back and forth in time.</p>

${step(2,'Three memories, one change')}
<p>Each copy has its own cache in its own memory. When something changes, only the copy that made the change knows about it. The more copies there are, the more old pages are around.</p>
<p>There's waste too. When three copies need the same page, it's worked out three times.</p>

${step(3,'Tell everybody, or share one memory')}
${options({q:'How three copies can show the same page',rows:[['Let each copy keep pages for a shorter time','Nothing to build.','More work for the database, and the page still jumps, only for a shorter while.'],['The copy with the change tells the others','The caches stay inside the copies, which is the fastest place.','It has to know who is running at the moment. And if one doesn\'t answer, does Ana wait?'],['One cache for all copies','A page is removed once, for everybody, and worked out once.','Every look into the cache is now a trip over the network, and there\'s one more machine that can fail.']],pick:2,why:'One shared cache. The trip costs about a millisecond, and the database gets far less work. If that millisecond mattered more than old names, for example for texts that change once a month, I\'d keep the caches inside the copies.'})}

${step(4,'Don\'t remove the old page. Move on.')}
<p>The caches move out of the copies into one shared server that keeps short texts in memory. I used Redis. A change is now removed once, for everybody. But one old problem returns.</p>
<h3>The slow reader is back</h3>
<p>In Challenge 6, slow Dee put an old list back into the cache after Ben had removed it. A counter stopped her, because one program could check the counter and store the list under one lock. Now Dee's request runs in another copy, and there's a network between her last check and storing the page.</p>
${fig('del','')}
<p>Every way of removing something has this weakness. It removes what's there <i>now</i>. It can't do anything about what arrives a moment later.</p>

<h3>A version for each item</h3>
<p>So the old page may stay where it is, as long as nobody <i>looks</i> there anymore. Each item gets a <b>version</b>, a short random word such as d0b5. The page is stored under "the drill, version d0b5". Whoever reads asks for the current version first, and then for the page with that version.</p>
<p>After a change, copy a removes nothing. It writes a new version, 365f. From then on, everybody asks for page 365f. It doesn't exist yet, so somebody makes it from the database. Dee asked for the version <i>before</i> she started to read, so her old page goes to d0b5, where nobody will look again.</p>
${fig('ver','')}
<p>The bad order still happens, and it does no harm. <b>I didn't stop the slow reader. I made sure that what it does has no effect.</b> This idea returns in several later chapters.</p>
${like('It works like a new edition of a leaflet','A shop prints a new price list and puts a sign at the door: "Edition 8 is valid."',[['The edition on the sign','The current version'],['Old leaflets still lie around','Old pages stay in the cache'],['A clerk adds more copies of edition 7 to the pile','Slow Dee stores her old page']],'Customers might still pick up an old leaflet and read it. The program can\'t, because it only ever asks for the page with the current version. And editions count up, while versions here are random words. If the cache restarts, counting would begin at 1 again, and an old "version 1" might still arrive.')}

<h3>If the new version is never written</h3>
<p>Copy a may save the new name and die before it writes the new version. Then nobody knows that something changed. So each page still expires by itself, now after four seconds.</p>

<h3>If the cache is gone</h3>
<p>The new machine can fail as well. The app has to go on without it, only slower.</p>
${fig('gone','')}
<p>Each copy gives the cache a tenth of a second. If there's no answer, it asks the database and leaves the cache alone for a second. The library that I used would have waited five seconds by default. <b>A helper that makes you wait longer than the work it saves isn't a helper</b>, so always look up how long your tools wait.</p>

<h3>Counting together</h3>
<p>The shared place is useful for one more thing: a limit of 100 requests in ten seconds per person. If each copy counted for itself, everybody would get three times as many. Redis adds one to a number in a single step, so there's no gap for a race. If Redis is away, nobody is counted, because this limit protects speed and not a promise.</p>
${sys('11')}

${step(5,'Less work for the database')}
<p>I ran the same load twice, once with a cache in each copy and once with the shared one, and counted how often the database had to do the work.</p>
${fig('','How often did the database have to work out a page or a list?',bars([['Each copy with its own cache',1024,'1,024 times'],['One cache for all three',595,'595 times','good']],1024),'Measured, with the same load.')}
<p>Before the change, Cal could see the old name for up to five seconds after the new one. Now all three copies say the same. I also stopped and froze the cache while people were using the app. They saw no errors, only slower pages.</p>

${step(6,'A millisecond, and one more machine')}
<p>A page from the cache now arrives about a millisecond later than before, because it has to travel. And there's one more machine to run and watch. In return, the database has about 40 percent less of this work to do, and the copies agree.</p>
<p>What the cache can't help with are searches in which everybody asks something different. All of those land at the one database. It's the only part that I can't simply start three times.</p>
${keep(['Several memories will disagree. What all of them need belongs in one place.','Removing something can be undone by a slow reader. A new version can\'t.','Ask for the version before you read, not after.','Everything has to work without the helper, and quickly.'])}`,
init(){
pick('three',{t:'Cal reloads the page of the drill',opts:[['1st time: copy a',cards([['copy a says','Hammer drill','g']]),'The new name. Copy a made the change itself.','good'],['2nd time: copy b',cards([['copy b says','Drill','r']]),'The old name again. Copy b knows nothing.','bad'],['3rd time: copy a',cards([['copy a says','Hammer drill','g']]),'And back. In my test this went on for up to five seconds.','']]});
const show=v=>S=>chips([['database: '+(S.db?'Hammer drill':'Drill'),''],...(v?[['version: '+(S.v?'365f':'d0b5'),'y'],['page d0b5: '+(S.p[0]??'empty'),''],['page 365f: '+(S.p[1]??'empty'),S.p[1]?'g':'']]:[['cache: '+(S.c??'empty'),S.c=='Drill'&&S.db?'r':'']])]),nmz=S=>S.db?'Hammer drill':'Drill';
const B={names:['Dee','Ana'],let:['D','A'],btn:['d','a'],cls:'da',head:['Copy c, for slow Dee','Copy a, for Ana']};
game($('del'),{...B,title:'One shared cache, and the page is thrown away',init:()=>({db:0,c:null}),show:show(0),progs:[[{n:'Read the database',s:S=>'reads: '+nmz(S),do:S=>S.d=nmz(S)},{n:'Put it into the cache',s:'puts it in',do:S=>S.c=S.d}],[{n:'Save the new name',s:'saves',do:S=>S.db=1},{n:'Throw the page away',s:'throws away',do:S=>S.c=null}]],pre:[0],bad:S=>S.c=='Drill',end:S=>S.c=='Drill'?['Everybody reads the old name now, at all three copies.','bad']:['The cache is right, or empty. Try to let Dee finish last.','good']});
game($('ver'),{...B,title:'One shared cache, with versions',many:1,init:()=>({db:0,v:0,p:[null,null]}),show:show(1),progs:[[{n:'Ask for the version',s:S=>'version '+(S.v?'365f':'d0b5'),do:S=>S.w=S.v},{n:'Read the database',s:S=>'reads: '+nmz(S),do:S=>S.d=nmz(S)},{n:'Put it under that version',s:S=>'puts it under '+(S.w?'365f':'d0b5'),do:S=>S.p[S.w]=S.d}],[{n:'Save the new name',s:'saves',do:S=>S.db=1},{n:'Write a new version',s:'version 365f',do:S=>S.v=1}]],pre:[0,0],bad:S=>S.p[S.v]=='Drill',end:S=>S.p[0]=='Drill'?['The old page lies under d0b5. Everybody looks under 365f.','good']:['Whoever looks under 365f gets the new name.','good'],tally:n=>[`1,000 orders, and ${n} times an old name under the current version.`,'good']});
pick('gone',{t:'What does Cal notice?',opts:[['The cache is stopped',cards([['Search','from the database, a bit slower','y'],['Borrow','as always, it never asks the cache','g']]),'Nobody sees an error.','good'],['The cache is frozen',cards([['The first question','waits 0.1 seconds, then asks the database','y'],['The others','skip the cache for a second','g']]),'Silence is worse than a clear "no", because you have to wait to notice it.','']]});
}};
