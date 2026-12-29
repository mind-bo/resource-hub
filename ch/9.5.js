CH['9.5']={alt:'Ana carries a box labelled ResourceHub. Cal opens another box that looks the same.',
hero(s){scene(s,{l:'ana',r:'cal',lt:['Just open it.'],rt:['No setup?'],mid:`<g transform="translate(0 14)"><path d="M-84 -44L0 -72L84 -44V44L0 74L-84 44Z" fill="${V('bg')}" stroke="${V('ink')}" stroke-width="3" stroke-linejoin="round"/><path d="M-84 -44L0 -14L84 -44M0 -14V74" fill="none" stroke="${V('ink')}" stroke-width="3" stroke-linejoin="round"/></g>`+tx(-44,34,'program',15,'ink','middle')+tx(44,34,'Python',15,'ink','middle')+tx(0,-26,'libraries',15,'ink','middle')})},
html:`
${step(1,'It works on my computer, and not on Cal\'s')}
<p>Cal would like to run ResourceHub too. I send him instructions: install Python 3.13 and no other version, then eleven libraries in these exact versions, then copy the folder. And make sure that nothing else uses the same network port.</p>
<p>An hour later his screen says "ModuleNotFoundError: No module named 'fastapi'". All I can say is that it works on my computer.</p>
<p>This is a short stop between Challenges 9 and 10, which explains the odd number. Soon I want to start three copies, and I can't do this by hand for each of them.</p>

${step(2,'The program needs the machine around it')}
<p>The program isn't complete without its surroundings. It needs a certain Python, certain libraries and a few system files. On my computer they've been there for so long that I no longer see them. On Cal's computer some are missing and others have the wrong version.</p>
<p>So the instructions describe only part of what the program needs, and <b>nobody notices the missing part until it runs somewhere else.</b></p>

${step(3,'Describe the machine, or send it along')}
${options({q:'How to make the program start anywhere',rows:[['Written instructions','Nothing to learn.','Every person can get a step wrong, and every computer is a bit different.'],['A complete virtual computer','Everything is included, even its own operating system.','It takes gigabytes, starts slowly, and each one needs its own share of memory.'],['A package with the program and its surroundings','It starts in less than a second, and it\'s the same everywhere.','It shares the core of the operating system with everything else, so the wall around it is thinner.']],pick:2,why:'The package. I want to start several copies quickly on one machine, and I trust the program inside. If I had to run programs written by strangers, the thicker wall of a virtual computer would be worth its weight.'})}

${step(4,'A program that sees less')}
<p>I used Docker, a tool that builds and starts such packages. Everything goes into one package that never changes: the program, Python in the right version, the libraries and the system files. The package is an <dfn>image</dfn>. A running one is a <dfn>container</dfn>, and you can start as many containers from one image as you like.</p>
${ask('cal','So a container is a small computer inside my computer?')}
<p>It's often drawn that way, but it isn't one. A container is a normal program that runs on your computer like all others. The operating system just shows it less: <i>its own</i> files, its own network and its own list of programs. <b>It's a program that sees less.</b> (These packages expect Linux. On Windows and Mac, Docker first starts a small Linux machine in the background, and the containers are programs in there.)</p>
${like('It works like a shipping container','The harbor doesn\'t need to know what\'s inside. Every crane fits every container.',[['A standard box for any cargo','One package for any program'],['Packed once and never opened on the way','The image never changes'],['Any ship and any truck can carry it','Any computer with the right tool can start it']],'A steel box is sealed and separate from the ship. This one shares the core of the operating system with everything else on the computer. And unlike cargo, anything the program stores inside is gone when the box is replaced.')}

<h3>First surprise: the bookings are gone</h3>
<p>When the program writes a file, it goes into a thin layer that belongs to this one container. If you replace the container, that layer is gone, with all bookings in it. And replacing is normal: that's how you install a new version.</p>
<p>So everything that must survive has to live outside. A <dfn>volume</dfn> is a folder that belongs to the computer and is only lent to the container.</p>
${fig('gone','')}

<h3>Second surprise: healthy, and out of reach</h3>
<p>The container starts. A small check inside asks the program every few seconds whether it's well, and it says yes. But the browser shows an error page.</p>
<p>A program can choose whom it listens to, and mine listened only to its own machine. On a laptop that was a sensible precaution. In a container, "my own machine" means the inside of the box. The check is inside and gets through. You're outside.</p>
${fig('addr','')}
<p>So inside the box, the program now listens to everybody. The precaution moves to the edge of the box, where I open a single numbered entrance, a <dfn>port</dfn>. <b>A check that runs next to the program doesn't tell you whether anybody can reach it.</b></p>

<h3>The order of the layers</h3>
<p>An image is built in layers, one on top of the other, and each layer is kept. When you build again, everything below the first change is reused. So what rarely changes belongs at the bottom, and what changes daily on top.</p>
${fig('layers','')}
${sys('9.5')}

${step(5,'The same double booking, in containers')}
<p>I packed both copies from the last chapter into containers and ran the same test again. The drill was promised twice in <b>100 of 100 rounds</b>, exactly as before.</p>
<p>That's the expected result. A container makes a program run the same way everywhere, and that includes its mistakes. It says nothing about whether two copies know of each other.</p>

${step(6,'One more tool, and one more layer')}
<p>The price is another tool to learn, an image of about 220 MB, and a layer between me and the program when I look for a fault. In return, one command starts any number of identical copies.</p>
<p>Each of those copies still has its own idea of who has the drill. Now they need one place to ask.</p>
${keep(['An image is the program with its surroundings. A container is a running one.','A container is a program that sees less, not a small computer.','What must survive belongs in a volume. Everything else may be thrown away.','Check from where the user is, not only from inside the box.'])}`,
init(){
pick('gone',{t:'Ben has booked the drill. What does each command leave behind?',opts:[['Stop, start',cards([['The container','the same one again'],['In its own layer','still there','g'],['In the volume','still there','g']]),'Nothing is lost in either place.','good'],['New version',cards([['The container','a new one'],['In its own layer','gone','r'],['In the volume','still there','g']]),'Whoever kept the bookings inside the container has none now.',''],['Delete it all, with the volume',cards([['The container','gone'],['In its own layer','gone','r'],['In the volume','gone','r']]),'This also throws away the volume. It is meant for tests, and it is one small letter in the command, so be careful.','bad']]});
flow('addr',{t:'Who gets through?',h:200,alt:'A browser outside and a check inside a container, both asking the program.',nodes:{b:[6,60,'browser','outside',null,98],e:[46,60,'port 8000','the edge',null,112],p:[93,60,'program','in the box',null,112],h:[93,160,'check','in the box',null,112]},links:[['b','e'],['e','p'],['h','p']],plays:[['Listen to my own machine: the check',['h','p','h'],'"I am well." The check is inside, so it gets through.','good'],['Listen to my own machine: the browser',['b','e','b'],'An error. The request reaches the box, and inside nobody listens to strangers.','bad'],['Listen to everybody: the browser',['b','e','p','e','b'],'Now the program answers.','good']]});
pick('layers',{t:'One line of the program changes. What must be built again?',opts:[['Libraries first, program on top',chips([['Python: kept','g'],['libraries: kept','g'],['the program: new','y']]),'About a second. Only the top changes.','good'],['Program first, libraries on top',chips([['Python: kept','g'],['the program: new','y'],['libraries: all again','r']]),'Everything above the change is built again, every single time.','bad']]});
}};
