CH['19']={alt:'Two people with crowns. One is asleep, and the other has taken over.',
hero(s){scene(s,{l:'ben',r:'cal',lm:'sad',rm:'smile',lt:['zzz... I lead...'],rt:['No, I do.'],mid:[[-62,'soft','term 1'],[62,'key','term 2']].map(([x,c,t])=>`<path d="M${x-42} 34l-8 -58l26 22l24 -36l24 36l26 -22l-8 58z" fill="${V(c)}" stroke="${V('ink')}" stroke-width="3" stroke-linejoin="round"/>`+tx(x,66,t,18,'ink','middle')).join('')})},
html:`
${step(1,'Everything is announced twice')}
<p>The announcer carries every event from the shards to Kafka. There's only one of it. If it falls over at night, the bookings go on, but Ben gets no notices, the lists go stale, and this lasts until somebody wakes up and looks.</p>
<p>So I started two. They both do the same: look which events are waiting, send them, tick them off. I froze one of them right between looking and sending. The other went on working, and meanwhile Ben cancelled his booking. Then the first one woke up and finished its sentence. After that, the tape said:</p>
${chips([['1 listed',''],['2 asked',''],['3 approved',''],['4 cancelled','g'],['1 listed','r'],['2 asked','r'],['3 approved','r']])}
<p style="margin-top:1em">Everything is there twice, and the last word is "approved". The app's own readers can cope with that. They know each event by its name, and the builder asks the shard what's true. But the tape is there for everybody, also for readers that don't exist yet. Think of a partner site that simply shows the last thing it hears. For that one, the drill is taken forever.</p>

${step(2,'Dead and asleep look the same')}
<p>I want two things that pull in opposite directions. <b>One announcer must always be working, and there must never be two.</b> The two programs have to agree on one of them, the <dfn>leader</dfn>.</p>
<p>The second one should take over when the first one is dead. But it can't see that. It only sees that nothing comes. <b>From the outside, "working on something long" and "will never answer again" look exactly the same.</b> So whatever rule I choose, a leader that was only asleep may wake up and go on.</p>

${step(3,'Three attempts')}
${options({q:'How to make sure that only one announces',rows:[['A lock: whoever holds it leads','Simple. If the leader dies, its connection breaks, and the lock is free.','A frozen leader keeps its connection. In my test it still held the lock after 60 seconds.'],['A lock that runs out by itself','A silent leader is replaced after three seconds.','The old leader may wake up and send, because it doesn\'t know that its time is over.'],['A lock that runs out, and a receiver that refuses the old one','One announcer always leads, and an old leader has no effect.','The receiver has to be able to refuse, and taking over needs three steps in the right order.']],pick:2,why:'The third one, because it\'s the only one that gives both. If the order of events didn\'t matter, I wouldn\'t use a leader at all. The two workers from Challenge 14 share their jobs without one, and if an email goes out twice, it\'s no disaster.'})}

${step(4,'A lease, and a fence at the other end')}
<p>The workers in Challenge 14 already used a lock that runs out, the lease. This one belongs to the leader for three seconds, and it's renewed every second. If the leader falls silent, the lease ends by itself, and the other takes it.</p>
<p>Whose three seconds? Two computers never have exactly the same time. So only one clock counts, the one in the members' database. And each time somebody new leads, a number goes up by one, the <dfn>term</dfn>. First term, second term, third term.</p>
<p>Now the sleeper wakes up. Will it notice that it's no longer the leader? It checks its lease before each sending, after all.</p>
${fig('sleep','')}
<p>It can fall asleep <i>after</i> the check. "Then let it check again, right before sending!" There's always one more line of code between the last check and the sending, and it can fall asleep there. As long as the sleeper has to judge for itself whether it's allowed to, there's a gap.</p>

<h3>The listener decides</h3>
<p>So the check has to be somewhere that isn't asleep: at the other end, in Kafka. Before an announcer may send, it has to introduce itself there. Kafka gives each newcomer a higher number than the one before, and from then on refuses everybody with a lower number. So the newest counts, and only the newest.</p>
${fig('fence','')}
<p>The sleeper can wake up whenever it likes. It believes that it leads, it sends, and Kafka says: "Somebody newer has introduced themselves since." This is called <dfn>fencing</dfn>. The new leader puts up a fence behind itself.</p>
${like('It works like a hotel key card','When a new guest checks in, their card makes the lock on the door forget the old card.',[['The new guest\'s card','The new leader\'s number'],['The lock on the door','Kafka'],['The old card no longer opens the door','The old leader\'s events are refused']],'An old guest can\'t make their card valid again. An old announcer can: if it introduces itself to Kafka once more, it counts as the newest. That\'s why the order of the steps below matters.')}
<p><b>You can't stop somebody from believing that they lead. You can only make sure that it has no effect.</b> It's the same idea as with slow Dee in Challenge 11. She could store her old page, just in a place where nobody looks.</p>

<h3>The order of the steps</h3>
<p>The fence works only if it's put up in the right order. Suppose that announcer A takes the lease and freezes <i>before</i> its first word to Kafka. B takes over and works. Now A wakes up and introduces itself. Kafka knows nothing about leases. For Kafka, A is now the newest, and B, the real leader, is shut out.</p>
<p>So each new leader does three things, in just this order: take the lease, shut out the others at Kafka, and then <b>look once more</b> whether the lease is still its own. In this case, A looks again, sees that it's too late, and leaves without sending anything. B has been shut out, so it gives up its lease, and a new term begins. That costs a second, and the tape stays right.</p>
${sys('19')}

${step(5,'How long is there no leader?')}
<p>I stopped the leader in three ways, many times, and measured how long it took until the other announcer worked.</p>
${fig('','Until the other announcer takes over',bars([['The leader is stopped politely',.4,'0.4 seconds','good'],['The leader is killed',2.7,'2.7 seconds','ben'],['The leader freezes',3.1,'3.1 seconds','cal']],3.1),'Measured. These are the middle values of many tries. Whoever is stopped politely gives the lease back.')}
<p>In this time, events wait in the shards, and nothing is lost.</p>

${step(6,'Three seconds of silence')}
<p>The price is about three seconds without an announcer, now and then. A shorter lease would be quicker, but then the leader would lose its job whenever the network hiccups. Too patient or too nervous: there's no right length, only a choice.</p>
<p>So ask first whether you need a leader at all. It's only needed where the <i>order</i> counts and only one may speak. Often you can arrange the work so that it doesn't matter who does it.</p>
<p>This is the finished app, with twenty programs, databases included. One weakness is left. The two announcers agree because a third party decides, namely one row in one database. If that machine is gone, there are two announcers and nobody to ask. So the decision must not depend on any single machine.</p>
${keep(['You can\'t tell from the outside whether a program is dead or asleep.','A lease ends by itself, so nobody stays leader forever.','No check in the sender is enough. The receiver has to refuse the old one.','First ask whether you need a leader at all.'])}`,
init(){
const mk=f=>({names:['A','B'],let:['B','C'],btn:['b','c'],head:['Announcer A, term 1','Announcer B, term 2'],init:()=>({l:1,k:1,t:['2 asked'],w:0}),show:S=>chips([['the lease: '+(S.l==1?'A':'B'),'y'],...(f?[['the newest for Kafka: '+(S.k==1?'A':'B'),'']]:[]),['last on the tape: '+S.t[S.t.length-1],S.t.length>1&&S.t[S.t.length-1]=='3 approved'?'r':'']]),progs:[[{n:'Is the lease still mine?',s:S=>S.l==1?'yes, mine':'no, stops',do:S=>S.a=S.l==1},{n:'Send "3 approved"',s:S=>!S.a?'sends nothing':f&&S.k>1?'refused: too old':'sends 3',do:S=>{if(S.a&&!(f&&S.k>1))S.t.push('3 approved')}}],[{n:'3 seconds of silence: take the lease',s:'takes the lease',do:S=>S.l=2},...(f?[{n:'Introduce yourself to Kafka',s:'is the newest',do:S=>S.k=2}]:[]),{n:'Send "3 approved", then "4 cancelled"',s:'sends 3, 4',do:S=>S.t.push('3 approved','4 cancelled')}]],pre:f?[0]:[],bad:S=>S.t[S.t.length-1]!='4 cancelled'});
game($('sleep'),{title:'Event 3 is waiting. A may fall asleep at any point',...mk(0),end:S=>S.t[S.t.length-1]!='4 cancelled'?['The tape ends with "approved", although Ben has cancelled.','bad']:['The tape ends with "cancelled". Now let A fall asleep right after its check.','good']});
game($('fence'),{title:'The same, but Kafka only listens to the newest',...mk(1),many:1,end:()=>['The tape ends with "cancelled", whenever A wakes up.','good'],tally:n=>[`1,000 orders, and ${n} times a wrong end.`,'good']});
}};
