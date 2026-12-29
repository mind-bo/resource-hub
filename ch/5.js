CH['5']={alt:'A plug pulled out of the wall between Ana and Ben. Half of a page is written.',
hero(s){scene(s,{l:'ana',r:'ben',lm:'oh',rm:'oh',lt:['Handed ov'],rt:['And now?'],mid:paper(-40,-6,150,150,[['Loan of the drill','ink',16],['Ben has it','ben',17],['due 5 PM','ink',17],['condition: go','bad',17]])+`<path d="M130 120q-20 -10 -10 -50t-20 -50" fill="none" stroke="${V('ink')}" stroke-width="6" stroke-linecap="round"/><path d="M84 -10h34v26q0 10-17 10t-17-10z" fill="${V('soft')}" stroke="${V('ink')}" stroke-width="2.6"/><path d="M92 -10v-20M110 -10v-20" stroke="${V('ink')}" stroke-width="5" stroke-linecap="round"/>`})},
html:`
${step(1,'The program stops, and the promise is gone')}
<p>Everything the app knows is in the memory of one running program. If the program stops, that memory is gone. Ben stands at Ana's door with his pickup code, and the app has never heard of him.</p>
<p>The answer seems to be one line of code: save it in a file. Two questions make it a whole chapter. What's in the file if the program dies <i>while</i> it's saving? And when exactly may it tell Ben "Confirmed"?</p>

${step(2,'One press is many changes')}
<p>When Ana hands over the drill, she presses one button. In the records, that's six changes. The booking is fulfilled, a loan begins, the condition is noted, the history gets its lines, both people get a notice, and the request tag is kept with its answer.</p>
<p>The simplest way is to write each one into the file as it comes. Pull the plug somewhere, switch the program on again, and look at what's left.</p>
${fig('half','')}
<p>Almost every place is bad, and each in its own way. After the first line, the booking is used up and nobody has a loan. Ana can't try again, because the program says that the booking was already fulfilled. <b>The app is in a state that none of its rules knows</b>, and no screen can repair that.</p>

${step(3,'Which mistake can you repair?')}
<p>Writing takes time, and the program can die at any moment. So I have to choose what a crash is allowed to leave behind. There are two decisions: how to write, and when to speak.</p>
${options({q:'How to save, and when to tell Ben',rows:[['Write each change as it comes','Simple, and quick to build.','A crash leaves half of a handover.'],['Answer first, save a little later','Very fast. Many changes are saved in one go.','A crash loses bookings that people were told are confirmed.'],['All changes together, saved before the answer','Never half, and never a broken promise.','Everybody waits for the disk before they hear "Confirmed".']],pick:2,why:'All together, and saved before the answer. The worst case is a booking that Ben hasn\'t heard about, and asking again with the same tag repairs that. Nothing repairs a promise that nobody remembers. For counting page views, I\'d take the second option.'})}
${fig('order','')}

${step(4,'One small mark decides')}
<p>How can six lines be saved "all or none" if the program may die between any two of them? The trick is to let <i>one tiny thing</i> decide.</p>
<p>First write all six lines, in a way that doesn't count yet. Then write one last mark: "everything above is valid". If the program dies before the mark, whoever reads the file later ignores the lines without a mark. If it dies after the mark, everything is there. Half a mark counts as none.</p>
<p>The group of lines is a <dfn>transaction</dfn>, and the mark is the <dfn>commit</dfn>. I didn't build this myself. A <dfn>database</dfn> is a program that stores information in tables and finds it again, and this is one of its oldest skills. I used SQLite, which keeps all its tables in one file. Here is the same handover again:</p>
${fig('whole','')}
<p>Before the commit, it's as if nobody had asked. After it, everything is done. And in the last gap, where only the answer is lost, the tag was saved in the same transaction. So Ana's browser asks again and gets the first answer.</p>
${like('It works like signing a contract','You can write a contract for hours. It starts to count with the signature.',[['Pages without a signature','Lines without a commit'],['The signature','The commit'],['An unsigned draft is thrown away','After a crash, the unfinished lines are ignored']],'People can argue about what an unsigned draft meant. A database never does: without the commit, the lines are treated as if they had never been written.')}

<h3>What "saved" means</h3>
<p>When a program writes to a file, the data doesn't go straight to the disk. The operating system takes it, says "done", and brings it to the disk when it has time. If only the program dies, that's fine, because the operating system finishes the job. If the power fails, the data in its hands is lost too.</p>
<p>The protection is to wait until the disk itself confirms. This waiting is called a <dfn>sync</dfn>.</p>
${fig('sync','')}

<h3>One lock again</h3>
<p>Challenge 3 ended with a small lock per item. The file changes that, because SQLite allows only one transaction to write at a time, for the whole file. I could have kept the small locks as well, so I measured both, with 40 threads that change 40 different items:</p>
${fig('','The longest time that somebody had to wait',bars([['One lock per item',4.4,'4.4 seconds'],['One lock for the file',.08,'0.08 seconds','good']],4.4),'Measured.')}
<p>With small locks, everybody rushed to the file, found it busy, slept and tried again. With one lock there's one line, and everybody gets a turn. <b>The size of a lock has to match what is really shared</b>, and here that's the file. When a database can lock a single item, in Challenge 10, the small lock returns.</p>

<h3>A helper that watches the time</h3>
<p>Now the reminders from Challenge 4 can work too. A small helper goes through all items every ten seconds. It opens each one as a visitor would, and opening an item applies its deadlines and writes its reminders. I call it the <dfn>sweep</dfn>. If it's late, a reminder is late, and no answer is wrong.</p>
${sys('5')}

${step(5,'Killing the program 50 times')}
<p>A script killed the program while people were booking, and compared what they had been told with what was in the file. Then it did the same with two versions that I had broken on purpose.</p>
${fig('','In how many rounds was a promise lost, or something half done left behind?',bars([['The program, 50 kills',0,'0 of 50'],['Without transactions, 25 kills',13/25*100,'13 of 25'],['Answers first and saves later, 25 kills',24/25*100,'24 of 25']],100),'Measured. The broken versions show that the test can find the fault.')}
<p>This test has a limit. Killing the program says nothing about a power cut, and all three sync settings would pass it. For that part I rely on SQLite's documentation, and on the disk telling the truth. It helps to know which part of your confidence comes from a test and which from trust.</p>

${step(6,'What a safe "Confirmed" costs')}
<p>Every change now waits for the disk, and only one change can be saved at a time. For a neighborhood, both are easy to accept.</p>
<p>The program is correct, and it stays correct when it dies. I didn't know how fast it was, because I had never looked. In the next chapter, twenty neighbors open the front page at the same moment.</p>
${keep(['Things that belong together are saved together: one transaction, one commit.','Save first, then speak. You can repair a booking that nobody heard about, and not a broken promise.','A crash is a normal way to end. If the program survives it, you don\'t need a polite one.','Know what your test can see. Killing a program says nothing about a power cut.'])}`,
init(){
const ST=[['A','The booking R-1 is fulfilled'],['A','The loan L-1 begins'],['','The condition of the drill is noted'],['','The history gets its lines'],['','Ana and Ben get their notices'],['','The request tag is kept, with the answer']];
const parts=k=>chips(['booking fulfilled','loan','condition','history','notices','tag'].map((t,i)=>[t,i<k?'g':'r f']));
cut('half',{t:'Six lines, one after the other',hint:'pull the plug here',word:'the plug is pulled here',steps:ST,end:k=>[parts(k),['Nothing was written. Ana can simply try again.','The booking is used up, and nobody has the drill. Ana can\'t hand it over again.','A loan without a condition, and nobody was told.','Nobody can say later who did it.','Neither of them was told that the loan has begun.','Everything is there except the tag. Ana\'s browser asks again, and is refused.','Everything is there.'][k],k==0||k==6?'good':'bad'],cap:'Green is in the file after the restart.'});
cut('whole',{t:'The same six lines, in one transaction',hint:'pull the plug here',word:'the plug is pulled here',steps:[['','Begin'],...ST,['G','Commit: all of the above counts'],['A','Ana reads "Ben has the drill"']],end:k=>[parts(k>=8?6:0),k>=9?'Everything is there, and Ana knows it.':k==8?'Everything is there. Only the answer is lost, and the tag brings it back.':k==0?'Nothing has happened.':'The lines without a commit are ignored. It is as if nobody had asked.','good'],cap:'Try the gap just before the commit, and the one just after it.'});
pick('order',{t:'Two orders, and a crash in the gap',opts:[['Speak, then save',chips([['"Confirmed"','B'],['the program dies','r'],['save','f']]),'Ben has a promise that nobody remembers. Tomorrow, Cal gets the drill.','bad'],['Save, then speak',chips([['save','g'],['the program dies','r'],['"Confirmed"','f']]),'The booking exists, and Ben has heard nothing. He asks again with the same tag, and reads "Confirmed".','good']]});
pick('sync',{t:'How long to wait before saying "saved"?',opts:[['Not at all',cards([['The program is killed','safe','g'],['The power fails','the file may be damaged','r']]),'Fast, and a gamble.','bad'],['Sometimes',cards([['The program is killed','safe','g'],['The power fails','the last few commits may be gone','r']]),'The file stays whole, but somebody\'s "Confirmed" may be in the part that is gone.','bad'],['At every commit',cards([['The program is killed','safe','g'],['The power fails','safe','g']]),'This is my choice. A promise is a promise, also in a thunderstorm.','good']],cap:'These are SQLite\'s settings OFF, NORMAL and FULL, as its documentation describes them for the mode I use.'});
}};
