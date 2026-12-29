const TITLES={
'0':['Track one loan without contradictions','One drill and one borrower. Three checkboxes can already tell eight stories about it, and half of them are impossible.','State machines'],
'1':['Find a free slot in a calendar','One booking for next week blocks the drill today, because the program knows only one booking at a time.','Time intervals'],
'2':['Decide who may do what','Ben can approve his own request for a drill that belongs to Ana. The program has no idea who is asking.','Permissions'],
'3':['Stop two people booking one drill','Everybody gets their own screen, and two people are promised the same drill, although every rule is right.','Locks and race conditions'],
'4':['Survive a lost answer','Ben presses the button on a train and hears nothing. He can\'t tell whether he has a booking.','HTTP and idempotency'],
'5':['Keep promises through a crash','Everything lives in memory. If the program stops, or stops halfway through saving, a promise is lost.','Transactions'],
'6':['Stop repeating the same work','Twenty people open the same list at once, and not one of them gets an answer within a minute.','Caching'],
'7':['Search 100,000 items quickly','One search opens every item in the catalog and takes thirty seconds. Page two repeats lines from page one.','Indexes and pagination'],
'8':['Find out why one request failed','Ben reports an error from this morning. The program kept no record of it.','Logs and tracing'],
'9':['Run a second copy, and watch it fail','One machine is not enough, so I start the program twice. The drill is promised twice as well.','Scaling out'],
'9.5':['Make it run on any machine','The app runs on my computer. Cal tries to run it, and an hour later it still does not start.','Containers'],
'10':['Give all copies one source of truth','Three copies have to agree about every booking, even when one of them freezes while it holds a lock.','Shared database and row locks'],
'11':['Share one cache between copies','Ana renames her drill. Cal reloads three times and reads the new name, the old one, and the new one again.','Cache invalidation'],
'12':['Add a second database for reading','Searches slow down the bookings. A second database can take them, but it is always slightly behind.','Replication'],
'13':['Split the data across databases','One database has to save every booking of the town. The data must be cut without cutting through a decision.','Sharding'],
'14':['Move slow work to the background','Ben should get an email. When the mail server is slow, nobody can book a drill.','Job queues'],
'15':['Announce what happened, once','A booking has to inform more and more parts of the app, and each new part changes the booking code.','Event streams'],
'16':['Contain a slow part','Nothing is broken. A few searches are slow, and soon nobody can borrow anything.','Timeouts, circuit breakers, bulkheads'],
'17':['Prepare answers in advance','"What is free on Saturday?" is worked out from scratch for every person who asks.','Read models (CQRS)'],
'18':['Keep a rule across two databases','Everybody may borrow three things at once, but no single database sees everything one person has borrowed.','Sagas'],
'19':['Choose one leader','One program announces all news. A second one should take over if it dies, and it can\'t tell dead from asleep.','Leases and fencing'],
'20':['Agree when machines fail','So far, one machine always had the last word. I want a decision that survives the loss of any machine.','Consensus (Raft)']};
/* The Feedback button opens README.md of this branch on GitHub. On OWNER.github.io/REPO the address is worked out from the page's own address.
   With a domain of your own, write the repository into repo, such as 'https://github.com/OWNER/REPO'. If you rename the branch, change it here. */
const FEEDBACK={branch:'challenge-walkthrough',repo:''};
const readme=()=>{const o=/^([^.]+)\.github\.io$/.exec(location.hostname),p=location.pathname.split('/')[1],r=FEEDBACK.repo||(o?`https://github.com/${o[1]}/${p&&!p.includes('.')?p:location.hostname}`:'');return r?`${r}/blob/${FEEDBACK.branch}/README.md#give-feedback`:'README.md'};
CH.start={
top:`<p>System design, one problem at a time</p><h1>ResourceHub, step by step</h1><p>An app that lends a drill to a neighbor, built 22 times. It starts as one small program and ends as twenty that work together. Each version exists because the one before it failed.</p><svg role="img" aria-label="Ben asks whether the drill is free on Saturday. Ana says it depends."></svg>`,
hero(s){scene(s,{l:'ben',r:'ana',lt:['Is the drill free?'],rt:['That depends...'],mid:'<g transform="translate(0 24)">'+drill(1.15)+'</g>'})},
html:`
<p>Ana has a drill that she uses twice a year. Ben needs one on Saturday, and so does Cal. ResourceHub is an app for neighbors like them: you offer what you own, others ask for it, you say yes or no, and it comes back to you.</p>
<p>That sounds like a list with a few buttons. The difficult part is everything around it. Ben and Cal press "Borrow now" in the same second. The program dies while it's writing down the answer. One computer isn't enough, and two of them disagree about who has the drill. This site takes those problems one at a time and builds the answer to each.</p>

<h2>What I want to show</h2>
<p>Large systems come with a long list of terms: transactions, caches, replicas, sharding, consensus. You can learn what each one means and still not know when you'd need it, or what it costs you.</p>
<p>So I built the app in the opposite order. I started with the smallest program that works and used it until it failed. Then I asked what the program had taken for granted, and what would have to be true for it to work. Only then did I add something. <b>Every new part answers a problem that you'll see first.</b> For a few of them I had to imagine a much larger neighborhood, and I say so there.</p>

<h2>Six steps, the same in every chapter</h2>
<p>Each chapter goes through the same six steps. After a few chapters you'll be able to use them on problems of your own, and that's worth more than remembering my answers.</p>
<ol class="six6">
<li><b>The problem.</b> What goes wrong, told as a small scene.</li>
<li><b>Why it happens.</b> The mechanism behind it, in plain words.</li>
<li><b>The options.</b> What you could do, what each choice gives you, what it costs, and which one I took.</li>
<li><b>How it works.</b> The solution in detail, with something to try, and the whole system as it stands now.</li>
<li><b>The test.</b> How I checked it, with the numbers I measured.</li>
<li><b>The price.</b> What the solution costs and what it still can't do. That leads to the next chapter.</li>
</ol>
<p>A bar at the top of each chapter shows which step you're in, and takes you to any other.</p>

<h2>Watch the system grow</h2>
<p>This is the whole app after each chapter. You don't need to know any of these names yet. The same diagram returns in every chapter, with the new parts in yellow.</p>
<figure id="grow"><label for="growS"></label><input type="range" id="growS" min="0" max="20" value="0"><div class="sysbox"></div></figure>

<h2>What this is not</h2>
<div class="keep"><p><b>It's not the best way to build such an app.</b> These are my interpretations: one way to understand each problem, and one possible answer. Another engineer would decide some things differently and could be right.</p>
<p>I did it as a fun challenge, to learn these ideas and to understand them intuitively, with an example that's close to real life. A real neighborhood would be well served by the first eight steps or so. I built the later ones because I wanted to know how they work.</p></div>
<p>The neighborhood is invented, but I built and tested every step. Where a chapter says "measured", the number comes from running the program on one ordinary computer, so yours would differ. Where it says "a model", the picture is simplified so that you can play with it.</p>

<h2>How to read it</h2>
<p>Start at the beginning if you can, because each chapter continues from the one before. Most take about ten minutes, and Challenge 3 takes longer. You don't need to be able to program. There's very little code, and every technical word is explained <dfn>where it first appears</dfn>.</p>
<p>Most pictures have something to press or drag. Try to break things before you read on, because a solution is easier to remember once you've needed it.</p>
<div class="who"><div><svg viewBox="0 0 64 64" aria-hidden="true"><g transform="translate(32 37) scale(1.2)">${head('ana','smile')}</g></svg><p><b>Ana</b> owns the drill. She decides who gets it.</p></div><div><svg viewBox="0 0 64 64" aria-hidden="true"><g transform="translate(32 37) scale(1.2)">${head('ben','smile')}</g></svg><p><b>Ben</b> wants to borrow it, usually on Saturday.</p></div><div><svg viewBox="0 0 64 64" aria-hidden="true"><g transform="translate(32 37) scale(1.2)">${head('cal','smile')}</g></svg><p><b>Cal</b> wants it too, and asks the difficult questions.</p></div></div>

<h2 id="chapters">The chapters</h2>
<div class="toc">${[['One program, correct rules',['0','1','2']],['Many users at once',['3','4','5']],['Speed and insight',['6','7','8']],['Many copies of the program',['9','9.5','10','11']],['Scale and failure',['12','13','14','15','16','17','18']],['Agreement',['19','20']]].map(([h,L])=>`<h3>${h}</h3><ol>${L.map(n=>`<li><a href="#c${n.replace('.','-')}"><i>${n}</i><b>${TITLES[n][0]}</b><em>${TITLES[n][2]}</em><span>${TITLES[n][1]}</span></a></li>`).join('')}</ol>`).join('')}</div>

<h2 id="feedback">Feedback</h2>
<p>Did a chapter lose you? Did I get something wrong, or would you have solved a problem differently? I'd like to know.</p>
<p>Feedback is a pull request on GitHub: you add one small file with your notes, and we can discuss it there. You can do all of it in the browser, with a free GitHub account. The instructions take you through it.</p>
<p><a class="go" href="${readme()}">How to give feedback</a></p>`,
init(){const f=$('grow'),r=$('growS'),d=()=>{const k=ORD[r.value];f.querySelector('label').textContent=`After Challenge ${k}: ${TITLES[k][0]}`;drawSys(f.querySelector('.sysbox'),k,{bare:1})};r.oninput=d;d()}};
