CH['8']={alt:'Ben on the phone. A magnifying glass over a long log, with one line lit up.',
hero(s){scene(s,{l:'ben',r:'ana',lm:'oh',lt:['It said "No answer"!'],rt:['When? Where?'],rm:'oh',mid:box(-120,-78,240,160)+['9eff  arrived','b2fa  loaded','7c01  member','b2fa  refused','9eff  answered','b2fa  answered'].map((t,i)=>tx(-104,-52+i*24,t,16,t[0]=='b'?'ink':'soft')).join('')+`<circle cx="62" cy="14" r="42" fill="none" stroke="${V('ink')}" stroke-width="7"/><path d="M92 46l30 34" stroke="${V('ink')}" stroke-width="12" stroke-linecap="round"/>`})},
html:`
${step(1,'Ben calls, and I can\'t answer')}
<p>Ben is on the phone. "I pressed 'Send request', and it said 'No answer'. What happened?"</p>
<p>I can't tell him. Did his request arrive? Was the drill booked? Did the program fail, or was it only slow? The program has no record of it.</p>

${step(2,'Only changes were written down')}
<p>Each item has a history, but it records what <i>changed</i>. If something went wrong, nothing changed, and there's no line about it.</p>
<p>You can't look at it afterwards either. What went on inside the program was in its memory, and that's gone a moment later. So the program has to write down what it does <i>while</i> it does it. Being able to tell from the outside what went on inside is called <dfn>observability</dfn>.</p>
<p>The obvious step is to let the program print more: "Request arrived." "Loaded the drill." "Refused." Such a list is a <dfn>log</dfn>. Here is one, from a busy moment. Which "refused" was Ben's?</p>
${fig('mix','')}
<p>Forty threads write into the same list, and their stories lie on top of each other.</p>

${step(3,'What to write, and how much')}
${options({q:'What the program should write about each request',rows:[['Nothing, and try to repeat the problem','No work and no storage.','Many problems need a busy moment. They never come back while you\'re looking.'],['One summary line at the end','Short and easy to read.','If the program dies halfway, the end never comes, and neither does the line.'],['A line per step, all with the same number','You can follow one request, and see where it stopped.','More to store, and private things might end up in it.']],pick:2,why:'A line per step with a shared number. After a failure I need to know where the request stopped, and a summary can\'t tell me that. Storing the lines costs little. Keeping secrets out of them takes a rule, which follows below. For a small script that one person runs at night, a summary line is enough.'})}

${step(4,'One number for each request')}
<p>Each request gets a number of its own, and <b>every line about it carries that number</b>. Go back to the figure and press b2fa, and one story appears. Ben's browser makes the number and shows it when something fails, so he can say on the phone: "It says b2fa."</p>
${like('It works like a parcel number','Thousands of parcels pass through a depot. You find yours because every scan carries its number.',[['The number on the parcel','The number of the request'],['Each scan on the way','Each line in the log'],['The last scan shows where it got stuck','The last line shows where the request stopped']],'A parcel carries its label with it. Inside a program nothing travels along by itself. The number has to be kept somewhere that every step of this one request can reach, and no other request can.')}
<p>Python has a place for that: a variable with its own value for each request. The number goes in at the start, and whoever writes a line finds it there. The desk doesn't even know that it exists.</p>

<h3>The gaps show the time</h3>
<p>Each line also says how many milliseconds have passed since the request arrived, and a line is written when its step is <i>done</i>. So <b>the gap before a line is the time that the step took</b>.</p>
<p>Here are three calls from Ben. Each time, his phone said "No answer". It says that when it has tried a few times without getting a proper answer. Read the lines and decide what to tell him.</p>
${fig('three','')}
<p>The same words on the phone, and three different truths. On Monday nothing was saved, because another program held the file. On Tuesday nothing was saved, because of a bug. On Wednesday <i>the booking exists</i>. Look for the line that says what was saved, because that's what people need to know first.</p>

<h3>What must stay out</h3>
<p>A log gets copied, searched and sent to people who help. That makes it an easy place to leak something private. "Don't log passwords" isn't enough as a rule, because people type anything anywhere. Somebody will enter an address in the search box, or a password in the field for the email.</p>
<p>So my rule doesn't look at what the text says. It looks at where it comes from: <b>text that a person typed stays out.</b></p>
${fig('typed','')}
${sys('8')}

${step(5,'Three faults on purpose, and one secret word')}
<p>I caused the three failures above on purpose: I held the file from another program, I put a bug into the code, and I closed the page during a slow save. Each time, the log alone had to tell what happened and whether anything was saved. It did.</p>
<p>For the rule about private text, a test types a made-up word into every field of the app and then searches the log for it. If the word is there, the test fails.</p>
<h3>How many people can one program serve?</h3>
<p>The same lines can measure speed, for the first time under real load. The goal is that 95 of 100 searches take less than 300 ms. I let made-up people click around in the catalog of 100,000 items, with a pause of about two seconds between clicks.</p>
${fig('','95 of 100 searches came within',bars([['100 people, the best of three runs',164,'164 ms','good'],['100 people, the worst of three runs',252,'252 ms','good'],['200 people',1662,'1,662 ms']],1662),'Measured. The goal is 300 ms.')}
<p>So one program can serve a hundred people, and two hundred are too many.</p>
<p>The log also found something that I'd never have thought of. A search that needs a tenth of a millisecond had waited a whole second for its turn. In Challenge 6 I had limited how many searches may run at once. That was right while all searches were slow. Now it made quick ones wait behind a slow one. I loosened the limit, and the slowest front pages went from 169 to 9 ms. <b>When you remove one bottleneck, the next one becomes visible.</b></p>

${step(6,'More to store, and still only one program')}
<p>The price is one more file that grows with every request, and a strict rule that sometimes hides something useful. When a search is slow, the log says that the search box was filled in, but not with what. I prefer that to a leak.</p>
<p>The program is now correct and fast, and it can explain itself. But there's only one of it. It carries about a hundred people, and if it stops, everybody stops. The obvious answer is to start it twice.</p>
${keep(['Give each request a number, and put it on every line.','Write a line when a step is done. The gaps then show where the time went.','Say what was saved. After a failure, it\'s the first question.','Decide what stays out of the log by where it comes from, not by what it says.'])}`,
init(){
const M=[['9eff','arrived','GET, the list'],['b2fa','arrived','POST, book the drill'],['7c01','arrived','POST, book the tent'],['9eff','loaded','from the cache'],['b2fa','loaded','EQ-1001'],['7c01','loaded','EQ-1002'],['7c01','decided','R-1 is Pending'],['b2fa','refused','the slot is taken'],['9eff','answered','200'],['7c01','saved','5 rows'],['b2fa','answered','409'],['7c01','answered','200']],lg=id=>`<div class="log">${M.map(m=>`<span class="${id&&m[0]!=id?'x':''}">${id?m[0]+'  ':''}${m[1].padEnd(10)}${m[2]}</span>`).join('\n')}</div>`;
pick('mix',{t:'The log of one busy moment',opts:[['Without numbers',lg(''),'Which of these lines are about Ben?','bad'],['b2fa',lg('b2fa'),'Ben asked for the drill, and the slot was taken. Nothing broke.','good'],['7c01',lg('7c01'),'Somebody booked the tent, and it was saved.','good'],['9eff',lg('9eff'),'Somebody opened the list, and got it from the cache.','good']]});
const T=a=>`<div class="log">${a.map(([ms,t,m])=>`${String(ms).padStart(8)} ms  ${m?`<mark>${t}</mark>`:t}`).join('\n')}</div>`;
pick('three',{t:'"No answer", three times',opts:[['Monday',T([['0.0','arrived: book the drill'],['1.2','Ben is signed in'],['5,012.6','failed: the file was busy',1],['5,012.6','answered 500']]),'It waited five seconds for its turn to write, and gave up. Another program, a backup for example, held the file. Nothing was saved, so Ben can try again.','bad'],['Tuesday',T([['0.0','arrived: book the drill'],['2.3','decided: R-1 is Pending'],['2.9','rolled back, nothing is saved',1],['3.4','failed: in the part that writes notices'],['3.5','answered 500']]),'A mistake in my code. Because of the transaction, the booking did not stay behind half done. Trying again will not help him.','bad'],['Wednesday',T([['0.0','arrived: book the drill'],['2.4','decided: R-1 is Pending'],['2,005.0','saved, 5 rows',1],['2,005.5','answered 200, but nobody was there any more',1]]),'The booking exists. Saving took two seconds, and Ben had already closed the page.','good']],cap:'Shortened from real runs in which I caused each of the three on purpose.'});
pick('typed',{t:'What goes into the log?',opts:[['Cal searches for something',cards([['He typed','"12 Example Street"'],['The log says','the search box was filled in','g']]),'Which box was used is enough to explain a slow search.'],['Ben signs in',cards([['He typed','his email and a password'],['The log says','M-102, and whether it was right','g']]),'A number is enough to find him in the database, if you have the right to look there.'],['Something breaks',cards([['The error says','KeyError: \'12 Example Street\''],['The log says','KeyError, and where in the code','g']]),'Error messages love to repeat what somebody typed. So the log keeps the kind and the place, and not the message.']]});
}};
