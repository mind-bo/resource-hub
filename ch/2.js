CH['2']={alt:'Ben approves his own request while Ana watches, surprised.',
hero(s){scene(s,{l:'ana',r:'ben',lm:'oh',lt:['Wait, that\'s mine!'],rt:['I hereby approve','my own request'],mid:paper(0,10,220,130,[['Request R-1','ink',20],['from   Ben','ben',18],['for   Ana\'s drill','ana',18],['approved by  Ben','bad',18]])})},
html:`
${step(1,'Ben approves his own request')}
<p>The program knows every item by name and can find a free hour in any calendar. It carries out each command correctly, no matter who gives it.</p>
<p>So whoever sits at the keyboard can ask for the drill, approve that request, take the drill, and then settle the dispute about whether it came back. Ana bought the drill, and she has no say at any point.</p>
<p>From now on, each command has to answer a second question: <b>who is asking, and may this person do this to this record?</b></p>

${step(2,'"Owner" doesn\'t describe a person')}
<p>Many programs begin with two kinds of people. You mark Ana as an owner and Ben as a borrower. Owners may approve, and borrowers may ask. It works until Ben buys a tent.</p>
${ask('ben','So am I an owner now, or a borrower?')}
<p>He is both. He owns the tent and borrows the drill. If he's marked as an owner, he may approve requests for Ana's drill. If he's marked as a borrower, he can't approve requests for his own tent. No mark on Ben can be right, because "owner" doesn't describe Ben. It describes Ben <i>and a particular thing</i>.</p>

${step(3,'Where to keep the permission')}
${options({q:'Where to keep who may do what',rows:[['A label on the person','One look at the person answers every question.','It\'s wrong as soon as somebody owns one thing and borrows another.'],['A list of rights for each person and item','You can grant anything to anybody.','Every new item adds entries that somebody has to keep correct, and a stale entry is a security hole.'],['Compare two names each time','Nothing extra is stored, so nothing can be out of date.','You can\'t make exceptions, such as letting Ana\'s sister approve for her.']],pick:2,why:'Comparing names. The record already says who owns the item and who asked for it, and this app needs no exceptions. If owners could share an item with their family, I\'d need the list.'})}

${step(4,'Compare two names, before anything else')}
<p>For each command, the program compares the person who asks with the people named in the record. If you're named as the owner, you may do what owners do. Choose a person and a thing, and see what follows.</p>
${fig('may','')}
<p>One person stands apart, the <dfn>operator</dfn>. When Ana says that the drill never came back and Ben says that it did, somebody neutral has to decide. The operator can do that and nothing else. An operator who could also approve and cancel bookings would have power over everybody's garage. <b>Give a special role one special power, not all of them.</b></p>
${like('It works like a building with a front desk','You show a badge, and the desk decides which doors open for you.',[['The badge says who you are','Signing in tells the program who is asking'],['The desk checks the name on the office door','The program compares you with the owner in the record'],['You can open your own office and not your neighbor\'s','You can approve for your items and not for others']],'A badge usually opens the same doors all day. Here the answer depends on the single record you\'re asking about, so the program checks again for every command.')}

<h3>Permission comes first</h3>
<p>Cal is curious and tries to approve Ben's request for Ana's drill. The program has two reasons to refuse: Cal isn't the owner, and the request has already expired. Does it matter which one it checks first?</p>
${fig('first','')}
<p>In the first order, Cal was refused and still learned something about Ben. By trying one command after another, he could find out quite a lot about his neighbors. So the permission check always comes first, and a stranger hears the same sentence whatever is in the record.</p>

<h3>Seeing is a permission too</h3>
<p>The same thinking applies to everything the program displays. Here is one booking, as four people see it.</p>
${fig('see','')}
<p>Cal has to know that the drill is taken, or he can't plan. He doesn't need to know by whom, so he sees "taken" and no name.</p>
<p>Now look at the pickup code. It's a number that Ben gets with his booking, and he tells it to Ana at her door. Ben sees 4821, and Ana is told to ask Ben for it, although it's her drill. When Ana types the code, the loan starts, and from then on Ben is responsible. If she could read the code herself, she could start a loan while Ben is at home. Because she can't, a correct code proves that <b>Ben gave it to her</b>.</p>

<h3>Record both accounts</h3>
<p>"It never came back." "I put it in front of the garage." The program can't know who's right, and it shouldn't pretend to. It keeps both accounts in the words of the two people, stops lending the drill, and waits for the operator. The condition of the drill is noted at each handover, with the name of the person who noted it.</p>

<h3>Where people are stored</h3>
<p>Ben has something to do with two items, but items share nothing. If the drill and the tent each kept their own copy of Ben, one of them would soon have an old address. So people get a place of their own, and an item knows only a member number, such as <span class="code">M-102</span>. That's enough to compare. "Each item is decided on its own" stays true.</p>
${sys('2')}

${step(5,'Every command, by everybody')}
<p>There are 30 different steps in the program and four kinds of people: the owner, the borrower, a stranger and the operator. That makes 120 pairs, and one test tries all of them. 36 are allowed. The other 84 are refused because of the person, and nothing changes in the records.</p>
<p>Each step is tried in a situation in which it would normally work. That matters. If you test "approve" when there's nothing to approve, everybody is refused, and you've learned nothing about permissions.</p>
<p>At this point nobody proves who they are. You say your name, and the program believes you. Signing in with a password comes with Challenge 4.</p>

${step(6,'What strictness costs, and a hidden assumption')}
<p>Comparing names is simple and it's rigid. Ana can't ask her sister to approve while she's away, and a request that she doesn't see will expire. I accepted that for this app.</p>
<p>The rules are now complete, except for one that waits until Challenge 18. A whole loan works from beginning to end, on one keyboard. And that keyboard hides an assumption: <b>only one thing happens at a time.</b> The program checks that a slot is free and then writes the booking. Nothing can come between the two, because the next person is still waiting for the keyboard. The next chapter takes the keyboard away.</p>
${keep(['Owner and borrower are relations between a person and a record. Don\'t store them on the person. Only a job that covers every record, like the operator\'s, belongs there.','Check the permission before everything else, so that a refusal tells a stranger nothing.','For each line you display, ask who is looking.','When people disagree, keep both accounts and don\'t invent a verdict.'])}`,
init(){
{let p='Ben',i='drill';const O={drill:'Ana',tent:'Ben'},el=$('may');const d=()=>{const own=O[i]==p,op=p=='operator',L=[['ask to borrow it',!own&&!op],['approve or decline a request',own],['block a day for yourself',own],['hand it over',own],['take back your own request',!own&&!op],['settle a dispute',op]];el.innerHTML=`<p class="t">Who, and to what?</p><div class="row" role="group" aria-label="Person">${['Ana','Ben','Cal','operator'].map(x=>`<button data-p="${x}" aria-pressed="${x==p}">${x}</button>`).join('')}</div><div class="row" role="group" aria-label="Thing">${[['drill','Ana\'s drill'],['tent','Ben\'s tent']].map(x=>`<button data-i="${x[0]}" aria-pressed="${x[0]==i}">${x[1]}</button>`).join('')}</div>${chips(L.map(([t,y])=>[(y?'✓ ':'✗ ')+t,y?'g':'f']))}<p class="say" aria-live="polite">${op?'The operator is not a member and has one power only.':own?`${p} is the owner here.`:`${p} can only be a borrower here.`}</p><figcaption>Compare Ben and the drill with Ben and the tent. Nothing about Ben has changed.</figcaption>`;el.querySelectorAll('button').forEach(b=>b.onclick=()=>{const q=b.dataset.p?`[data-p="${b.dataset.p}"]`:`[data-i="${b.dataset.i}"]`;b.dataset.p?p=b.dataset.p:i=b.dataset.i;d();el.querySelector(q).focus()})};d()}
pick('first',{t:'Cal tries to approve Ben\'s request',opts:[['First look at the request',chips([['Cal: approve R-1','C'],['Is it still open? No','r']]),'"R-1 has expired, so it cannot be approved." Now Cal knows that there was a request, and what became of it.','bad'],['First look at Cal',chips([['Cal: approve R-1','C'],['Is Cal the owner? No','g']]),'"Only the owner can approve a request." Cal has learned nothing.','good']]});
pick('see',{t:'Ben\'s booking of the drill. Who is looking?',opts:[['Ana, the owner',cards([['Who','Ben'],['When','Saturday, 2 to 5 PM'],['Pickup code','"ask Ben for it"','y']]),'She sees everything except the code.'],['Ben, the borrower',cards([['Who','you'],['When','Saturday, 2 to 5 PM'],['Pickup code','4821','y'],['Where','Ana\'s address']]),'He gets the address and the code, as long as the booking is confirmed.'],['Cal, a neighbor',cards([['Who','not shown'],['When','taken, 2 to 5:30 PM'],['Pickup code','not shown']]),'He sees that the drill is taken, and not by whom.'],['The operator',cards([['Who','not shown'],['When','taken, 2 to 5:30 PM'],['Pickup code','not shown']]),'There is no dispute, so there is nothing for the operator to see.']]})
}};
