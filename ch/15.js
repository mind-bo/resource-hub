CH['15']={alt:'Ana speaks into a megaphone. A long tape with events leads to three listeners.',
hero(s){scene(s,{l:'ana',r:'ben',lt:['I approved R-1.'],rt:['Good to know!'],mid:`<g>${['1 listed','2 asked','3 approved'].map((t,i)=>box(-124+i*84,-30,80,60,'ink',i==2?'key':'bg')+`<text x="${-84+i*84}" y="6" font-size="13" font-weight="600" text-anchor="middle" style="fill:${V(i==2?'dk':'ink')}">${t}</text>`).join('')}</g>`+tx(0,60,'it stays on the tape',17,'ink','middle')})},
html:`
${step(1,'One yes, four things to do')}
<p>When Ana says yes, one transaction does four things. It confirms the booking. It writes a line for the history. It makes a notice for Ben. It adds a job for an email.</p>
<p>Only the first is the booking. The rest are <i>reactions</i> to it, and the list will grow, with statistics, a map and a monthly report. Each time, somebody has to open the code of the booking, the most delicate place in the whole app, and add something that has nothing to do with bookings.</p>

${step(2,'The booking knows everybody who is curious')}
<p>So far, the booking goes from door to door and tells each part what to do. It has to know all of them, and it has to wait until all of them are done.</p>
<p>What if it only said, once, for everybody to hear: "Ana approved R-1, at 10:00"? Whoever is interested can listen, and the booking doesn't even know who that is.</p>
<p>Such a sentence is an <dfn>event</dfn>: a short statement about something that <i>has happened</i>. It's not the same as a job.</p>
${table(['A job (Challenge 14)','An event'],[['"Send Ben an email."','"Ana approved R-1."'],['an order','a fact'],['one worker does it','anybody may read it'],['then it is gone','it stays']])}
<p>Because it lies in the past, nobody can refuse it, and it never changes.</p>

${step(3,'Orders, or news')}
${options({q:'How the other parts learn about a booking',rows:[['The booking does everything itself','All in one commit, and nothing arrives late.','Each new part changes the booking code and makes every booking a bit slower.'],['A table of jobs for each interested part','No new machine. The workers already exist.','The booking still has to know who wants what.'],['The booking announces it once, and others read','A new reader connects without touching the booking.','Several more programs to run, and everything arrives a moment later.']],pick:2,why:'At this size, honestly, the table of jobs would be enough. I chose the announcement because I wanted to understand it, and because it wins as soon as many teams or programs want to know the same thing.'})}

${step(4,'A tape with bookmarks')}
<p>The events need a place that keeps them. I used Kafka, and the idea behind it is a simple one: a long tape. New events are added at the end, and I've told it never to remove anything. Each reader has a bookmark that says how far it has read.</p>
<p>Quite a lot follows from that. A slow reader doesn't hold up a fast one. A reader that was away for an hour goes on at its bookmark. And one that joins next year can start at the beginning and catch up on everything.</p>
${fig('tape','')}
${like('It works like a newspaper archive','The paper prints what happened. It doesn\'t know who reads it.',[['A printed article','An event'],['The archive of all issues','The tape'],['Your bookmark','How far a reader has got']],'You read an article twice and simply shrug. A program that reads an event twice may act twice, so each reader has to remember what it has already handled.')}
<h3>Order, where it matters</h3>
<p>One tape for everything would soon be too narrow. So there are four, called <dfn>partitions</dfn>, and the item decides which one an event goes to. Everything about the drill lies on the same tape, so "approved" always comes before "cancelled". Between the drill and the tent there's no order, and nobody needs one. It's the same cut as in Challenge 13.</p>

<h3>The gap between two systems</h3>
<p>The booking is saved in a shard. The event has to go to Kafka. These are two systems, and there's no common commit.</p>
${fig('gap','')}
<p>If the program saves first, the event can get lost. If it tells first, it may tell of something that never happened. Challenge 14 already had the cure: a note, in the same commit. The booking writes its event into the shard <i>along with itself</i>. A small program, the <b>announcer</b>, looks there five times a second, carries what's waiting to Kafka, and ticks it off. This way of doing it is called an <dfn>outbox</dfn>.</p>
<p>If the announcer dies after sending and before ticking off, it sends the event again. "At least once", as with the emails.</p>
<h3>Readers that can hear something twice</h3>
<p>So each reader has to notice a repetition. Each event has a fixed name, such as 1001.4, the fourth event of item 1001. The reader writes down what it has already done, in the same commit as its own work. "1001.4? I have that. Next." It's the request tag of Challenge 4, used by machines. <b>Give it a name, and remember the name together with the result.</b></p>

<h3>Everything a moment later</h3>
<p>Ben used to get his notice in the same instant as Ana's yes. Now the event travels first: to the tape, to the reader, to Ben. That takes about a tenth of a second. For news from other people that's fine. The email takes the same way: the notifier hears the event, writes the notice, and adds the job for the email.</p>
<p>Ben's own history is different. If he cancels something and it's missing from his Activity, the trouble of Challenge 12 is back. The same cure works. His number says that he's caused seven events, and the history has six from him. So it isn't complete for him yet, and the program reads from the shards.</p>
${sys('15')}

${step(5,'Is it faster, and what if Kafka stops?')}
<p>I measured how long a confirmation takes before and after the change, and then I stopped Kafka while people were booking.</p>
${fig('','Half of the confirmations took less than',bars([['Before, with all reactions inside',34,'34 ms'],['Now, with one event',28,'28 ms','good']],34),'Measured. When Kafka was stopped, bookings went on as if nothing had happened, and the events came later.')}
<p>It's six milliseconds. For that alone, nobody should set up four more programs. The gain is that the next interested reader connects to the tape, and nobody touches the booking.</p>
<p>I also tried the nicest consequence. The history that people read is now just <i>something made from the tape</i>. If it's broken, or if I want it in another form, I throw it away and play the tape from the beginning, while people go on booking. Only the notices need care. They've already been read, and nobody wants to be told everything a second time.</p>

${step(6,'More programs, and news that is a little old')}
<p>The price is four more programs, news that arrives a tenth of a second later, and readers that must be able to handle repetitions.</p>
<p>There are now seventeen programs running, counting the databases and a mail server for testing. (The log is only a file.) If one of the helpers stops, bookings go on. I tried that with every one of them. But I had only ever switched them <i>off</i>. I had never made one of them slow.</p>
${keep(['A job says "do this". An event says "this happened".','Save the event together with the change, and let somebody else carry it.','Whoever listens must be able to hear something twice.','What was made from events can be thrown away and made again.'])}`,
init(){
const E=['listed','asked','approved','cancelled','asked','approved'];
slide('tape',{t:'One tape, two readers',min:0,max:6,at:4,label:v=>`${v} event${v==1?'':'s'} on the tape`,html:v=>{const h=v,n=Math.max(0,Math.min(v,2));return `<div class="chips" style="flex-wrap:wrap">${E.slice(0,v).map((t,i)=>`<span class="${i==v-1?'y':''}">${i+1} ${t}</span>`).join('')||'<span>empty</span>'}</div>`+cards([['History','has read '+h+' of '+v,'g'],['Notifier','has read '+n+' of '+v+(v>2?', it was switched off':''),n<v?'':'g'],['A new reader, tomorrow','begins at 1']])},say:v=>v>2?['The history doesn\'t wait for the notifier. The notifier will go on at number 3.','']:['Both are up to date.','good']});
pick('gap',{t:'Booking and event, and a crash between them',opts:[['Save, then tell',chips([['R-1 approved','g'],['crash','r'],['event','f']]),'The booking exists, and nobody ever hears of it.','bad'],['Tell, then save',chips([['event is out','r'],['crash','r'],['R-1 approved','f']]),'Everybody hears of a booking that doesn\'t exist.','bad'],['Both in the shard, then carry',chips([['R-1 approved + event waiting','g'],['crash','r'],['the announcer finds it and sends it','g']]),'The booking and its event can\'t be separated. At worst, it is sent twice.','good']]});
}};
