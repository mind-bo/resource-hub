CH['1']={alt:'Cal and Ben look at a calendar sheet. Ben has Saturday from 2 to 5 PM.',
hero(s){scene(s,{l:'ben',r:'cal',lt:['2 to 5 PM is mine'],rt:['And at 1:30?'],rm:'oh',mid:paper(0,0,230,180,[['Saturday','ink',22],['9 to 2','good',18],['2 to 5    Ben','ben',18],['5 to 5:30  check','soft',18],['5:30 to 6:30','good',18]])+`<g stroke="${V('ink')}" stroke-width="3"><path d="M-70 -100v22M0 -100v22M70 -100v22"/></g>`})},
html:`
${step(1,'A promise for later blocks the drill today')}
<p>The program can follow one loan of one drill. I gave it to a whole neighborhood, and it failed in two ways.</p>
<p>First, somebody owns three identical drills, and the program only knows "the drill". Which one is out? Second, Cal books a drill for a Saturday in two weeks, and from that moment nobody can borrow it today.</p>
<p>What people want to know sounds like one question: is it free on Saturday? The program has to answer two: <b>which item, and does this period fit into its calendar?</b></p>

${step(2,'The program has no names and no calendar')}
<p>Both failures have the same cause. The program stores a single answer, "reserved" or "not reserved", for a single thing. But "reserved" means nothing without knowing <i>what</i> is reserved and <i>for when</i>.</p>
<p>Names are the easy part. Each physical thing gets its own code: the drill is <span class="code">EQ-1001</span>, the tent is <span class="code">EQ-1002</span>. Three identical drills are three items with three codes, because one of them can break while the others are fine.</p>
<p>The calendar is harder. The program has to look at two periods and decide whether they get in each other's way, and it has to be right to the minute.</p>

${step(3,'How to compare two periods')}
<p>Ben has the drill from 2 to 5 PM, and Cal asks for a period of his own. There are three ways to find out whether they collide.</p>
${options({q:'How to detect that two bookings collide',rows:[['List the ways they can overlap','It follows how you\'d explain it to somebody: Cal starts before Ben, or in the middle, or lies around him.','You need at least four cases, and you can never be sure that you didn\'t forget one.'],['Ask when they do not overlap','There are only two cases, and they cover everything.','You have to think in the negative, which takes a moment to get used to.'],['Cut the day into fixed slots','No comparison at all. A slot is taken or it isn\'t.','Everybody has to book whole slots. Nobody can have the drill from 1:15 to 2:40.']],pick:1,why:'Asking when they don\'t overlap. It keeps free choice of times and is still only two comparisons. Fixed slots would win for a dentist, where every visit has the same length.'})}

${step(4,'One comparison, three kinds of time')}
<p>Two periods don't collide in exactly two situations: Cal is done before Ben begins, or Cal begins after Ben is done. If neither is true, they overlap. Move Cal's booking and check it.</p>
${fig('over','')}
<p>Look at the edges. Cal may end in the same minute in which Ben begins, because <b>touching isn't overlapping</b>. Otherwise two bookings could never follow each other directly.</p>

<h3>Every booking has two ends</h3>
<p>Touching creates a practical problem. Ben brings the drill back at 5 PM, and Cal is already at the door. When does Ana check that it still works?</p>
<p>So the calendar keeps 30 minutes after each booking for an inspection. That gives each booking two ends that are easy to confuse. Ben has to be back at 5:00. The calendar is free again from 5:30. The program stores both times.</p>
<p>Cal wants the drill from 9 AM and would like to keep it as long as possible. Find out how long that is.</p>
${fig('edge','')}
<p>Until 1:30 PM works, and 1:31 is refused. The program has no notion of "nearly". If one minute were allowed today, nobody could say where the limit is.</p>
${like('It works like a hotel room','A room is booked from one day to another, and housekeeping needs time between two guests.',[['The room number','The code of the item, EQ-1001'],['Checkout time','The time when the borrower must be back'],['Cleaning before the next guest','The 30 minutes for the inspection']],'A hotel can put you in another room of the same kind, and everybody checks out at the same hour. Here you book one particular drill, and every booking can begin and end at any minute.')}

<h3>Owners have plans too</h3>
<p>Bookings aren't the only thing in a calendar. Ana doesn't want visitors at 3 AM, and on one Sunday she needs the drill herself. A booking has to fit with three kinds of time:</p>
${table(['Kind of time','Who makes it','A booking must'],[['<b>Window:</b> the item may be out','the owner','fit completely inside one of them'],['<b>Owner block:</b> the owner needs it','the owner','stay outside (only the inspection may reach into it)'],['<b>Blocked period:</b> a booking plus its 30 minutes','follows from the bookings','not overlap any of them']])}
${fig('kinds','')}
<p>The third case is worth a second look. Two windows, 9 to 12 and 12 to 6, are not the same as one window from 9 to 6. Perhaps Ana goes to work at noon and her sister takes over. If the program merged them, it would be guessing.</p>

<h3>A request is not a promise</h3>
<p>Ben, Cal and four others ask for the same Saturday afternoon. Should the program refuse everybody but the first? No, because Ana decides who gets her drill, not the order of arrival. So a request that waits for her <b>holds nothing</b>. Any number of people may ask for the same time. When she says yes to one, all overlapping requests are declined in the same step.</p>
<p>There's a faster way if the owner has allowed it in advance: <b>"Borrow now"</b>. If the time is free and the item is there, the program confirms at once. A request waits for the owner, and "Borrow now" doesn't. Both become a booking in the calendar.</p>

<h3>Available, or ready?</h3>
<p>One word still causes trouble: "available". The drill is with Ben right now, and nobody has it next Saturday. Is it available?</p>
${fig('ready','')}
<p>These are two questions. <b>Available</b> is about time: is the period free in the calendar? <b>Ready</b> is about the object: is it here now, in working order? To ask for next week, you need the first. To hand the drill over, you need the second. To borrow on the spot, you need both.</p>
${sys('1')}

${step(5,'The edges, and the day with 23 hours')}
<p>Rules like these fail at their edges, so that's where I tested: bookings that touch, bookings that are one minute too long, windows that meet at noon, and an inspection that reaches into an owner's block.</p>
<p>One case is easy to miss. Ana opens her drill "every Saturday at 9 AM, for eleven weeks". If the program adds 24 hours seven times for each week, her Saturdays start at 10 AM from the middle of March on. In most of the United States, one day in March has only 23 hours.</p>
<p>"24 hours later" is a length of time. "9 AM next Saturday" is a position on a clock. So the program counts lengths on a world clock that never changes for summer time, called <dfn>UTC</dfn>, and works out positions on the clock of the town where the drill hangs.</p>

${step(6,'What each item gives up by being separate')}
<p>I made one more decision here that looks odd at first. Each item has its own calendar, its own bookings and its own history, and shares nothing with the others. Even the numbering is separate: the first booking of the drill is R-1, and so is the first booking of the tent.</p>
<p>The price is that no part of the program sees everything at once. A question such as "what has Ben borrowed in total?" means asking every item. In return, trouble with the tent can never hold up the drill. <b>Each item is decided on its own.</b> Many later chapters build on this sentence.</p>
<p>What's still missing is people. Ben can ask for the drill, approve his own request, hand the drill to himself, and settle the dispute about it in his own favor. The program carries out each step correctly, because it knows what is asked and not who is asking.</p>
${keep(['Give every physical thing its own name.','Two periods don\'t overlap if one ends before the other begins. That is the whole rule.','A booking has two ends: when the borrower must be back, and when the calendar is free.','Available is about time. Ready is about the object.'])}`,
init(){
const C=(a,b)=>`<div class="cal">${grid()}${a}${b||''}</div>`,bar=(cls,s,e,t,top)=>`<div class="bk ${cls}" style="left:${pc(s)};width:${wd(e-s)}${top!=null?`;top:${top}px`:''}"><b>${t}</b></div>`;
slide('over',{t:'Ben has 2 to 5 PM. Move Cal\'s two hours.',min:570,max:1020,step:15,at:780,label:v=>`Cal: ${hm(v)} to ${hm(v+120)}`,html:v=>C(bar('ben',840,1020,'Ben'),bar('calb',v,v+120,'Cal'))+cards([['Is Cal done before Ben begins?',v+120<=840?'yes':'no',v+120<=840?'g':''],['Does Cal begin after Ben is done?',v>=1020?'yes':'no',v>=1020?'g':'']]),say:v=>v+120<=840||v>=1020?['One yes is enough. They do not overlap.','good']:['No, twice. They overlap.','bad'],cap:'This picture leaves out the half hour for the check. It comes next.'});
slide('edge',{t:'Cal starts at 9 AM. When must he be back?',min:780,max:840,at:795,label:v=>`Cal is back at ${hm(v)}`,html:v=>C(bk('ben',840,1020,'Ben'),bk('calb',540,v,'Cal')),say:v=>v<=810?[v==810?'It fits. The check ends at 2:00 PM exactly.':`It fits, with ${810-v} minutes to spare.`,'good']:[`Refused, by ${v-810} minute${v==811?'':'s'}. The check would end at ${hm(v+30)}.`,'bad'],cap:'Striped is the half hour for the check.'});
const win=(s,e,t)=>`<div class="bk" style="left:${pc(s)};width:${wd(e-s)};top:8px;border-color:${V('good')};background:${V('goodbg')};color:${V('good')}"><b>${t}</b></div>`,blk=(s,e,t)=>`<div class="bk" style="left:${pc(s)};width:${wd(e-s)};top:8px;background:${V('line')}"><b>${t}</b></div>`;
pick('kinds',{t:'Does Cal\'s booking fit?',opts:[['Inside a window',C(win(540,1110,'window'),bk('calb',600,720,'Cal')),'Yes. The whole period lies in one window.','good'],['After the window',C(win(540,840,'window'),bk('calb',780,900,'Cal')),'No. Ana does not lend the drill after 2 PM.','bad'],['Across two windows',C(win(540,720,'window 1')+win(720,1080,'window 2'),bk('calb',660,780,'Cal')),'No. No single window holds the whole period.','bad'],['Before a block',C(win(540,720,'window')+blk(720,900,'Ana needs it'),bk('calb',600,720,'Cal')),'Yes. Only the check reaches into the block, and by then the drill is home with Ana.','good']]});
const rd=(a,b,t,c)=>[cards([['Next Saturday',a?'free in the calendar':'promised to somebody',a?'g':'r'],['The drill now',b?'on its hook':'out with Ben',b?'g':'r']]),t,c];
pick('ready',{t:'Two questions about one drill',opts:[['Out today, free on Saturday',...rd(1,0,'Cal can book Saturday. He can\'t take it now.','')],['Here today, taken on Saturday',...rd(0,1,'Cal can take it now, if he is back in time. He can\'t have Saturday.','')],['Here and free',...rd(1,1,'Both are possible.','good')]]})
}};
