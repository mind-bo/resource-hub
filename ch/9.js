CH['9']={alt:'Two identical boxes, each with its own calendar. One says Ben, the other says Cal.',
hero(s){scene(s,{l:'ben',r:'cal',lt:['It\'s mine.'],rt:['It\'s mine.'],mid:paper(-62,0,108,140,[['copy a','soft',16],['Sat, 2 to 5','ink',15],['Ben','ben',24]])+paper(62,0,108,140,[['copy b','soft',16],['Sat, 2 to 5','ink',15],['Cal','cal',24]])})},
html:`
${step(1,'Two copies, and two people with one drill')}
<p>One program carries about a hundred people, and if it stops, nobody can borrow anything. Both problems seem to have the same solution: start the program twice, on two computers. Half of the people use copy a, the other half copy b. If one stops, the other goes on.</p>
<p>That needs no change to the program. I had tested it for eight chapters, and it was correct. So Ben's request goes to copy a, and Cal's goes to copy b. In Challenge 3, only certain orders went wrong. Try to find an order that goes <i>right</i> here.</p>
${fig('two','')}
<p>There is none. Both copies take their lock, look carefully and save in a proper transaction, and both people are told "Confirmed".</p>

${step(2,'Copy b doesn\'t know')}
<p>This <b>isn't a race</b>. In a race the order of steps decides, and here every order fails, even if Cal comes an hour after Ben. The reason is simpler. Copy b looked into its own file, and there was no booking. That was true. The booking is in another file, on another computer.</p>
<p>What about the two protections that I had built? Look at where each of them lives. The lock from Challenge 3 is an object in the memory of one program, and copy b has its own memory with its own lock. The transaction from Challenge 5 lives in the file, and each copy has its own file.</p>
${fig('reach','')}
<p><b>A protection reaches as far as the place where it lives.</b> To keep two requests apart, there has to be something that both of them must touch.</p>
${like('It works like two reception desks','A hotel opens a second desk, and each desk keeps its own paper calendar.',[['Two desks','Copies a and b'],['A calendar at each desk','A file for each copy'],['Both receptionists sell room 12','Both copies confirm the drill']],'Two receptionists would talk to each other by the evening and notice. Two programs never notice, because neither of them has a reason to ask.')}

${step(3,'Five ways to repair it')}
${options({q:'How two copies could agree',rows:[['Send each person always to the same copy','Easy to set up.','Ben and Cal want the same drill, and still ask two different files.'],['Send each item always to the same copy','Everybody who wants the drill asks the same file.','If that copy stops, its items are gone with it. And a list has to ask every copy.'],['Copy a tells copy b about each booking','Each copy keeps its own data close by.','When the line between them breaks, they disagree again, and that\'s when it matters.'],['Both open one file on a network drive','The program stays the same.','SQLite warns against it. In the mode I use, the programs share memory beside the file, and two computers have no memory in common.'],['Both ask one shared database','One place knows every booking.','A new kind of machine to run, and every question has to travel to it.']],pick:4,why:'The shared database. It\'s the only option here in which both requests reliably touch the same thing, from any computer. It\'s also the most work, so it gets its own chapter, Challenge 10. The second option returns in Challenge 13, when one database is no longer enough.'})}

${step(4,'Finding everything that exists twice')}
<p>The shared database comes in the next chapter. Before I can build it, I need to know what has to move there. The double booking is the fault that you notice first, but everything that the program "just knew" now exists twice. Guess what happens in each case before you press.</p>
${fig('else','')}
<p>All four are the same mistake. Somewhere the program relies on a sentence such as "there's only one of these". Nobody wrote that sentence down, because it was always true. <b>Before you run a second copy, go through the program and look for every "there is only one".</b></p>
<p>In the diagram, each copy still contains everything from Challenge 8: the rules, the lock, the tags and the cache. That's exactly why they disagree.</p>
${sys('9')}

${step(5,'A test that proves the fault')}
<p>I ran the real program in two copies, a hundred times. The drill was promised twice in <b>100 of 100 rounds</b>.</p>
<p>I also tried two programs with one file on the <i>same</i> computer. That worked, because both have to go through the same file. It confirms the explanation: what counts is whether there's something in common, not how many programs there are.</p>
<p>I kept the failing test. In Challenge 10, the same test has to show the opposite.</p>

${step(6,'More capacity, wrong answers')}
<p>Two copies serve more people and survive the loss of one computer. The price is that they give one drill to two people, reliably. Nobody would accept that trade, so the fault has to be fixed before the copies are of any use.</p>
<p>There's a practical problem to solve first. I start each copy by hand, on a computer that happens to have the right things installed. Somebody else couldn't start it at all.</p>
${keep(['Two correct programs aren\'t one correct program.','A lock reaches as far as the place where it lives.','If it goes wrong in every order, it isn\'t a race. Somebody doesn\'t know something.','Look for every sentence of the form "there is only one".'])}`,
init(){
const P=(i)=>[{n:'Take the lock',s:'has its lock',do:()=>{}},{n:'Look into my file',s:S=>S.f[i].length?'sees: taken':'sees: free',do:S=>S.ok[i]=!S.f[i].length},{n:'If free, save it',s:S=>S.ok[i]?'saves':'refuses',do:S=>S.ok[i]&&S.f[i].push(nm2[i])}];
game($('two'),{title:'Ben asks copy a, Cal asks copy b',names:nm2,head:['Copy a, for Ben','Copy b, for Cal'],btn:['b','c'],many:1,init:()=>({f:[[],[]],ok:[]}),progs:[P(0),P(1)],show:S=>cards([['File of a',S.f[0][0]?'Sat 2 to 5: Ben':'Sat 2 to 5: free'],['File of b',S.f[1][0]?'Sat 2 to 5: Cal':'Sat 2 to 5: free']]),bad:S=>S.f[0].length+S.f[1].length>1,end:()=>['Both are told "Confirmed". Neither copy did anything wrong.','bad'],tally:n=>[`1,000 orders, ${n.toLocaleString("en")} double bookings.`,'bad']});
pick('reach',{t:'How far does each protection reach?',opts:[['One program',cards([['The lock in memory','reaches both requests','g'],['The transaction in the file','reaches both requests','g']]),'Two requests in one program. This is the world of Challenges 3 to 8.','good'],['Two programs, one file',cards([['The lock in memory','each program has its own','r'],['The transaction in the file','both write to this file','g']]),'The lock is no use anymore, and the file still keeps them apart.','good'],['Two programs, two files',cards([['The lock in memory','each program has its own','r'],['The transaction in the file','each file has its own','r']]),'There is nothing left that both of them have to touch.','bad']]});
pick('else',{t:'What happens if these meet the other copy?',opts:[['Being signed in',chips([['Ben signs in at copy a','B'],['his next click goes to copy b',''],['"Sign in first."','r']]),'The ticket is only known to copy a.','bad'],['The request tag',chips([['Ben asks copy a, no answer','B'],['asks again, at copy b',''],['copy b has never seen 7f3a: a second booking','r']]),'The cure of Challenge 4 has a home too, and it is the file of copy a.','bad'],['The next number',chips([['Ana lists a saw at copy a: EQ-1102','A'],['Dee lists a tent at copy b: EQ-1102',''],['one number, two things','r']]),'Both count for themselves.','bad'],['The handover',chips([['Ana hands the drill to Ben at copy a','g'],['and to Cal at copy b','g'],['one drill, two loans','r']]),'Even the rule that a thing can only be lent once.','bad']]});
}};
