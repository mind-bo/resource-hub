CH['4']={alt:'Ben holds a phone that says Sending. A broken line leads to a server. Ana waits on the other side.',
hero(s){scene(s,{l:'ben',r:'ana',lm:'oh',lt:['Hello?'],rt:['He said nothing...'],rm:'oh',mid:box(-125,-60,74,124)+tx(-88,-20,'Sending',15,'ink','middle')+tx(-88,4,'...',22,'ink','middle')+ln(-48,0,-14,0,'bad',4)+ln(18,0,52,0,'bad',4)+tx(2,9,'✗',26,'bad','middle')+box(56,-60,78,124)+[0,1,2].map(i=>ln(66,-34+i*32,122,-34+i*32,'soft',3)+`<circle cx="118" cy="${-20+i*32}" r="4" fill="${V('good')}"/>`).join('')+tx(0,100,'was it booked?',19,'ink','middle')})},
html:`
${step(1,'Ben hears nothing')}
<p>Until now, using the app meant typing commands into a terminal. No neighbor will do that. So the app gets real pages in a browser: a search, a calendar and a button that says "Borrow now".</p>
<p>Ben is on a train and presses "Send request". The train enters a tunnel. His phone waits, and then it shows: no answer.</p>
<p>Does Ben have a request for the drill or not? If he presses again, he may ask twice. If he doesn't, he may wait for an answer from Ana that never comes. With "Borrow now" it's stranger still: the second try is refused because the drill is taken, and it's taken by Ben.</p>

${step(2,'Two different stories that look the same')}
<p>The browser and the program run on two computers and take turns. The browser sends a question, the program does the work and sends an answer. The program that waits for such questions is a <dfn>server</dfn>, and the language they speak is <dfn>HTTP</dfn>. Each question is called a <dfn>request</dfn>. That's an unlucky word here, because Ben also requests a drill. When I mean Ben asking Ana, I'll say so.</p>
<p>Inside the server, the part that decides about one item stays exactly as it was. From here on I'll call it the <b>desk</b>.</p>
<p>Both messages travel over a network, and either one can get lost. Break the line wherever you like.</p>
${fig('line','')}
<p>Either the question never arrived, and nothing happened. Or everything was done, and only the answer got lost. <b>From Ben's side, the two look exactly the same.</b> No phone can tell them apart, because silence contains no information.</p>
<p>Some requests can simply be repeated. HTTP marks them with the word <span class="code">GET</span>: they only look. A request marked <span class="code">POST</span> changes something, and there a repetition may do it twice.</p>

${step(3,'Repeat, don\'t repeat, or make repeating safe')}
${options({q:'What to do after silence',rows:[['Never repeat','Nothing is ever done twice.','If the question was lost, Ben waits for nothing. He has to find out for himself.'],['Always repeat','If the question was lost, it arrives now.','If only the answer was lost, Ana finds two requests from Ben.'],['Repeat, and mark it as the same question','Safe in both cases. The browser can do it without asking Ben.','The server has to remember every mark together with its answer.']],pick:2,why:'The marked repetition. The memory it needs is small, one line for each change, and it replaces a question that Ben can\'t answer. For something that only looks and changes nothing, always repeating is right, and no mark is needed.'})}

${step(4,'A tag that says "this is the same question"')}
<p>The server isn't troubled by a repetition. It's troubled by not being able to recognize one. Two equal questions could also be two wishes. So the question has to say which it is.</p>
<p>When Ben presses the button, the page makes up a random tag, say 7f3a. The tag goes along with the request and with every repetition of it. The server stores the tag together with the answer that it gave. If the same tag comes again, it doesn't decide again. It sends the first answer once more, word for word.</p>
${fig('key','')}
<p>I call it a <b>request tag</b>. The usual name is <i>idempotency key</i>, because something is <dfn>idempotent</dfn> if doing it twice has the same effect as doing it once. Now the page can repeat a request by itself until it hears something.</p>
${like('It works like an order number','You order by mail, hear nothing, and send the letter again with the same order number.',[['The order number','The request tag'],['The shop finds the number in its books','The server finds the tag'],['It sends a copy of the first confirmation','It sends the first answer again']],'A clerk might notice two identical letters even without a number, and would call you. The server never guesses. Without a tag, two equal requests are two requests.')}
${ask('cal','Why doesn\'t the server make the tag?')}
<p>Because then the tag would travel in the answer, and the answer is what got lost. The side that asks has to make it.</p>
<p>The page makes one tag per <i>intention</i>. Somebody who clicks twice by accident wants one thing, so both clicks carry the same tag. Once an answer has arrived, yes or no, the next press is a new wish and gets a new tag.</p>

<h3>Two repetitions at the same moment</h3>
<p>Suppose that the request and its repetition arrive together, and two threads take them. "Do I know this tag?" is a check. "Remember it" is a change. That's the race from Challenge 3, and the same lock closes it: the program looks for the tag while it holds the item's lock.</p>
${fig('twice','')}

<h3>How the server knows that it's Ben</h3>
<p>The desk has wanted to know who's asking since Challenge 2, but HTTP forgets everything between two requests.</p>
<p>So when Ben signs in with his password, the server gives his browser a long random text, like a ticket in a cloakroom, and notes "this ticket is M-102". The browser shows the ticket with each request. The ticket is a <dfn>cookie</dfn>, and the time from signing in to signing out is a <dfn>session</dfn>.</p>
${fig('way','')}

<h3>Four kinds of no</h3>
<p>Each answer starts with a number for programs, followed by a sentence for people. The number tells apart things that feel the same to an impatient person:</p>
${fig('codes','')}

<h3>News for people who aren't looking</h3>
<p>With a shared keyboard, people heard the news when they sat down. Now everybody is somewhere else, so each member gets a list of notices. A notice is written in the same step as the change it describes. Otherwise somebody could be confirmed and never hear about it.</p>
${sys('4')}

${step(5,'Every way to lose a message')}
<p>I tested repetitions in the ways in which they really happen:</p>
${table(['What happens','What the program does'],[['The network drops the first two answers','The page asks three times with one tag. There is one request.'],['Ten copies of a request arrive at the same moment','One of them is carried out. All ten get the same answer.'],['A refused request is repeated after the slot became free','It is refused again, because it is still the same question.'],['Cal sends a request with Ben\'s tag','He gets nothing of Ben\'s.']])}
<p>The third row looks strange at first. But if a repetition could turn a no into a yes, Ben would get a booking that he had already given up on.</p>

${step(6,'What the server has to remember')}
<p>The price is memory. Every change now stores a tag and an answer. And the tag only helps if the server still has it when the repetition comes.</p>
<p>That's the weak point. Accounts, promises, notices and all those tags are in the memory of one running program. The app looks finished, and it would lose everything if somebody closed the laptop.</p>
<p>There's a smaller gap as well. "Your pickup is in an hour" isn't caused by anybody, only by time. The program notices time when somebody opens the item, and the person who needs the reminder is the one who isn't looking. The next chapter closes both.</p>
${keep(['Silence is not a no. A lost question and a lost answer look the same.','Give every intention a tag, and repeating becomes safe. Then let the machine repeat.','The side that asks makes the tag, because the answer may never arrive.','Looking may be repeated freely. Changing may not, unless you have made it safe.'])}`,
init(){
pick('codes',{t:'Four ways to hear "no"',opts:[['401','','"Sign in first." The server doesn\'t know who you are.','bad'],['403','','"Only the owner can approve a request." The server knows who you are, and this is not yours to do.','bad'],['409','','"The slot is taken. The next free time is 5:30 PM." Your request is fine, but it does not fit how things stand.','bad'],['500','','"Something broke." The fault is in the program, not in what you did. Trying again may help.','bad']],cap:'With 409, the page can offer 5:30 PM as a button. With 500, the page tries again. If that keeps failing, it says "No answer".'});
flow('way',{t:'Two people, one server, many threads',h:250,alt:'Ben and Cal send requests to the server, a free thread takes each one, and the desk of the drill decides.',nodes:{b:[6,60,'ben'],c:[6,180,'cal'],s:[33,120,'server','reads the ticket',null,118],t1:[62,60,'a thread','',null,104],t2:[62,180,'a thread','',null,104],d:[92,120,'the desk','one lock',null,96]},links:[['b','s','ben'],['c','s','cal'],['s','t1'],['s','t2'],['t1','d'],['t2','d']],plays:[['Ben asks',['b','s','t1','d','t1','s','b'],'The ticket says M-102. A free thread takes the request, the desk decides, and the answer goes back.'],['Cal asks',['c','s','t2','d','t2','s','c'],'Another thread, the same desk. If Ben\'s thread holds the lock of the drill, this one waits.']],cap:'The server keeps 40 threads ready and gives each request to a free one. If all are busy, the next request waits.'});
cut('line',{t:'The way of one request',word:'the line breaks here',hint:'break the line here',last:'nothing broke',lastHint:'let everything arrive',steps:[['B','Ben presses the button'],['','The request travels to the server'],['G','The desk decides, and writes the booking'],['','The answer travels back'],['B','Ben reads "R-1 is Pending"']],from:1,end:k=>[cards([['On the server',k>=3?'R-1 is Pending':'nothing',k>=3?'g':''],['Ben sees',k==5?'"R-1 is Pending"':'nothing',k==5?'g':'r']]),k==5?'All is well.':k>=3?'It was done. Ben doesn\'t know.':'It was never done. Ben doesn\'t know.',k==5?'good':'bad']});
const K=(key,lost)=>{const twice=lost=='answer';return [chips([['Ben: ask'+(key?', tag 7f3a':''),'B'],twice?['done: R-1','g']:['lost on the way','r'],...(twice?[['answer lost','r']]:[]),['Ben: ask again'+(key?', tag 7f3a':''),'B'],twice?(key?['7f3a is known: R-1','g']:['done: R-2','r']):['done: R-1','g']]),twice?(key?'One booking. The second time, he gets the first answer.':'Two requests, one wish.'):'One booking. The first question never arrived.',twice&&!key?'bad':'good']};
pick('key',{t:'Ben asks, hears nothing, and asks again',opts:[['No tag, question lost',...K(0,'question')],['No tag, answer lost',...K(0,'answer')],['Tag, question lost',...K(1,'question')],['Tag, answer lost',...K(1,'answer')]],cap:'Without a tag, the right thing to do depends on something that Ben can\'t know. With a tag, it doesn\'t.'});
const look={n:'Take the lock',s:'takes the lock',can:S=>S.k==null,do:(S,i)=>S.k=i},ck={n:'Do I know 7f3a?',s:S=>S.keys?'yes, known':'no, new',do:(S,i)=>S.new[i]=!S.keys},wr={n:'If not: book, and keep it',s:(S,i)=>S.new[i]?'books':'gives the first answer',do:(S,i)=>{if(S.new[i]){S.n++;S.keys=1}}},go={n:'Give the lock back',s:'lock back',do:S=>S.k=null};
game($('twice'),{title:'The same request arrives twice. Two threads take it.',names:['One','Two'],head:['Ben\'s request','The same, again'],let:['B','A'],btn:['b','a'],cls:'an',many:1,init:()=>({k:null,keys:0,new:[],n:0}),progs:[[look,ck,wr,go],[look,ck,wr,go]],bad:S=>S.n>1,show:S=>chips([['bookings: '+S.n,S.n?'g':''],['tag 7f3a: '+(S.keys?'kept':'unknown'),S.keys?'g':''],['the lock: '+(S.k==null?'free':'taken'),S.k==null?'':'y']]),end:S=>['Both get the same answer, and there is one booking.','good'],wait:()=>'The lock is taken. This one waits, and will then find the tag.',tally:n=>[`1,000 orders, and ${n} times two bookings.`,'good'],pre:[0]});
}};
