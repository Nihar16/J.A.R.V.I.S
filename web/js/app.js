/* J.A.R.V.I.S UI behaviour.
 * Sections: palette + tabs, clock + schedule countdown, voice states,
 * chat (send/answer), voice input (listen), approvals (resolve/counts),
 * switches, emergency stop. Demo-only actions say "(Demo)" in their reply:
 * replace those with calls to your backend when you wire it up.
 * Voice input uses the browser's Web Speech API. In Chrome and Edge the
 * audio is sent to the browser maker's speech service, so it is not fully
 * offline. The mic only works on https:// or http://localhost.
 */
(function(){
function $(i){return document.getElementById(i)}
function p(n){return('0'+n).slice(-2)}
// 12-hour time with AM/PM, e.g. 5:11 PM or 5:11:08 PM
// ---- TIME ZONE ------------------------------------------------------------
// "Auto" follows the device's time zone and is re-checked every second, so the
// clock, greeting, schedule countdown and timestamps adjust by themselves when
// you travel or when daylight saving starts or ends. A fixed zone can be picked
// in the Control panel instead (saved in this browser).
var TZ={mode:'auto',zone:'',abbr:''};try{TZ.mode=localStorage.getItem('jarvis-tz')||'auto'}catch(e){}
function devZone(){try{return Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'}catch(e){return 'UTC'}}
TZ.zone=TZ.mode==='auto'?devZone():TZ.mode;
function parts(d,o){o.timeZone=TZ.zone;var r={};try{new Intl.DateTimeFormat('en-US',o).formatToParts(d).forEach(function(x){r[x.type]=x.value})}catch(e){o.timeZone='UTC';new Intl.DateTimeFormat('en-US',o).formatToParts(d).forEach(function(x){r[x.type]=x.value})}return r}
function t12(d,sec){var o={hour:'numeric',minute:'2-digit',hour12:true};if(sec)o.second='2-digit';var r=parts(d,o);return r.hour+':'+r.minute+(sec?':'+r.second:'')+' '+(r.dayPeriod||'').toUpperCase()}
function hms(d){var r=parts(d,{hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});return[+r.hour%24,+r.minute,+r.second]}
var P={cyan:['#5fe3ff','#bff6ff','#2b6b7c'],blue:['#3b8bff','#b9d4ff','#23406f'],ember:['#ff8a3d','#ffd2b0','#7a3a18'],ice:['#e8f4ff','#ffffff','#5f7180']};
// Palette: Ember is the default. The last choice is remembered in this browser.
function pal(name){var c=P[name]||P.ember,r=document.documentElement.style;r.setProperty('--a',c[0]);r.setProperty('--a2',c[1]);r.setProperty('--dim',c[2]);document.querySelectorAll('.pb').forEach(function(x){x.classList.toggle('on',x.dataset.p===name)});try{localStorage.setItem('jarvis-palette',name)}catch(e){}}
document.querySelectorAll('.pb').forEach(function(b){b.addEventListener('click',function(){pal(b.dataset.p)})});
var saved='ember';try{saved=localStorage.getItem('jarvis-palette')||'ember'}catch(e){}pal(saved);
document.querySelectorAll('.tab').forEach(function(t){t.addEventListener('click',function(){document.querySelectorAll('.tab').forEach(function(x){x.classList.toggle('on',x===t)})})});
var D=['SUN','MON','TUE','WED','THU','FRI','SAT'],M=['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'];
var rows=[].slice.call(document.querySelectorAll('.sch'));
function tick(){var d=new Date();
 var z=TZ.mode==='auto'?devZone():TZ.mode;if(z!==TZ.zone){var old=TZ.zone;TZ.zone=z;if(old&&window.jvAct)jvAct('JARVIS','Time zone changed to '+z.replace(/_/g,' ')+'.')}
 var dp=parts(d,{weekday:'short',day:'numeric',month:'short',year:'numeric',timeZoneName:'short'});
 if(TZ.abbr&&dp.timeZoneName!==TZ.abbr&&window.jvAct)jvAct('JARVIS','Clock now on '+dp.timeZoneName+'.');TZ.abbr=dp.timeZoneName;
 $('clk').textContent=t12(d,true);$('dte').textContent=(dp.weekday+' '+dp.day+' '+dp.month+' '+dp.year+' '+dp.timeZoneName).toUpperCase();$('dte').title=TZ.zone+(TZ.mode==='auto'?' (auto)':' (fixed)');
 var hm=hms(d),h=hm[0]+hm[1]/60;
 $('tod').textContent=hm[0]<12?'morning':hm[0]<18?'afternoon':'evening';
 var nx=rows.find(function(r){return +r.dataset.h>h})||rows[0];rows.forEach(function(r){r.classList.toggle('now',r===nx)});
 var nowS=hm[0]*3600+hm[1]*60+hm[2],tgt=Math.round(+nx.dataset.h*3600),s=(tgt-nowS+86400)%86400||86400;
 $('nxn').textContent=nx.children[1].textContent;$('cd').textContent=(s>=3600?Math.floor(s/3600)+'h ':'')+p(Math.floor(s%3600/60))+'m '+p(s%60)+'s'}
tick();setInterval(tick,1000);
var wv=$('wave');for(var i=0;i<60;i++){wv.appendChild(document.createElement('i'))}
// ---- VOICE WAVEFORM -------------------------------------------------------
// Bars follow real sound. While the mic is on they show your voice from the
// microphone (Web Audio analyser). While Jarvis speaks they follow its speech,
// word by word. The browser can't hand speech output to the page as audio, so
// Jarvis's side is driven by its word timings rather than the actual sound.
// When nothing is talking the line sits almost flat. window.JV_LEVEL (0..1)
// is shared with the particle core so it swells with the voice too.
var VW=(function(){
 var bars=[].slice.call(wv.children),n=bars.length,mode='idle',an=null,buf=null,stream=null,actx=null,env=0,lastB=0,ph=0,cur=new Array(n).fill(0);
 window.JV_LEVEL=0;
 function startMic(){if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia)return;
  navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}).then(function(s){
   stream=s;actx=ctx();if(actx.state==='suspended')actx.resume();
   var src=actx.createMediaStreamSource(s);an=actx.createAnalyser();an.fftSize=256;an.smoothingTimeConstant=.6;src.connect(an);buf=new Uint8Array(an.frequencyBinCount);mode='mic'}).catch(function(){mode='mic-sim'})}
 function ctx(){actx=actx||new (window.AudioContext||window.webkitAudioContext)();if(actx.state==='suspended')actx.resume();return actx}
 function stopMic(){if(stream){stream.getTracks().forEach(function(t){t.stop()});stream=null}an=null;if(mode==='mic'||mode==='mic-sim')mode='idle'}
 function bump(v){env=Math.max(env,v||1);lastB=performance.now()}
 function loop(){requestAnimationFrame(loop);if(document.body.classList.contains('paused'))return;
  var now=performance.now(),lvl=0,i,target=new Array(n);ph+=.08;
  if((mode==='mic'||mode==='out')&&an){an.getByteFrequencyData(buf);
   for(i=0;i<n;i++){var c=Math.abs(i-(n-1)/2)/((n-1)/2),bin=Math.min(buf.length-1,Math.floor(2+Math.pow(c,1.6)*buf.length*.55));target[i]=buf[bin]/255;lvl+=target[i]}
   lvl/=n}
  else if(mode==='tts'||mode==='mic-sim'){
   if(mode==='tts'&&now-lastB>260)bump(.55+Math.random()*.4);   // voices without word events still move
   env*=.9;
   for(i=0;i<n;i++){var c2=1-Math.abs(i-(n-1)/2)/((n-1)/2);target[i]=env*(.25+.75*c2)*(.55+.45*Math.abs(Math.sin(i*1.7+ph*3)*Math.cos(i*.53-ph*2)))}
   lvl=env*.7}
  else{for(i=0;i<n;i++)target[i]=.035+.02*Math.sin(i*.5+ph)}
  for(i=0;i<n;i++){cur[i]+=(target[i]-cur[i])*.45;bars[i].style.height=Math.max(4,Math.min(100,cur[i]*100)).toFixed(1)+'%'}
  window.JV_LEVEL+=(lvl-window.JV_LEVEL)*.3}
 requestAnimationFrame(loop);
 return{ctx:ctx,out:function(a){an=a;buf=new Uint8Array(a.frequencyBinCount);mode='out';wv.classList.add('speak')},outEnd:function(){if(mode==='out'){mode='idle';an=null}wv.classList.remove('speak')},mic:startMic,stopMic:stopMic,speaking:function(on){mode=on?'tts':(mode==='tts'?'idle':mode);wv.classList.toggle('speak',!!on);if(on)bump(.8)},word:function(){bump(.75+Math.random()*.25)},heard:function(){if(mode==='mic-sim')bump(.8)}};
})();
var states=document.querySelectorAll('#states div');
// Voice/typing state indicator. Order of a request: TYPING or LISTENING (input),
// then THINKING -> PLANNING -> EXECUTING. Earlier steps get a tick, the unused
// input mode is dimmed. STANDBY clears everything.
var ORDER=['TYPING','LISTENING','THINKING','PLANNING','EXECUTING'],via=null;
function setS(s){$('vs').textContent=s;var i=ORDER.indexOf(s);if(s==='TYPING'||s==='LISTENING')via=s;if(s==='STANDBY')via=null;
 states.forEach(function(d){var k=ORDER.indexOf(d.dataset.s),inp=k<2;
  d.classList.toggle('on',d.dataset.s===s);
  d.classList.toggle('done',i>1&&(inp?d.dataset.s===via:k<i));
  d.classList.toggle('skip',i>1&&inp&&via&&d.dataset.s!==via)});
 wv.classList.toggle('typing',s==='TYPING')}
function now(){return t12(new Date(),true)}
window.jvAct=function(a,b,c){act(a,b,c)};
function act(who,txt,w){var a=document.createElement('div');a.className='ai'+(w?' w':'');a.innerHTML='<span class="t"></span><b></b><span></span>';a.children[0].textContent=now();a.children[1].textContent=who;a.children[2].textContent=txt;$('act').insertBefore(a,$('act').firstChild)}
var log=$('chatlog'),inp=$('cin');
function add(cls,txt,who){var d=new Date(),m=document.createElement('div');m.className='msg '+cls;m.textContent=txt;var me=document.createElement('div');me.className='meta';me.textContent=who+' · '+t12(d);m.appendChild(me);log.appendChild(m);log.scrollTop=log.scrollHeight}
(function(){var sel=$('tzpick');if(!sel)return;var zones=[];try{zones=Intl.supportedValuesOf('timeZone')}catch(e){}
 if(!zones.length)zones=['America/Vancouver','America/Los_Angeles','America/Toronto','America/New_York','Europe/London','Europe/Paris','Asia/Kolkata','Asia/Tokyo','Australia/Sydney','UTC'];
 var o=document.createElement('option');o.value='auto';o.textContent='Auto · '+devZone().replace(/_/g,' ');sel.appendChild(o);
 zones.forEach(function(z){var e=document.createElement('option');e.value=z;e.textContent=z.replace(/_/g,' ');sel.appendChild(e)});
 sel.value=TZ.mode;if(sel.value!==TZ.mode)sel.value='auto';
 sel.addEventListener('change',function(){TZ.mode=sel.value;try{localStorage.setItem('jarvis-tz',sel.value)}catch(e){}tick()});
 setInterval(function(){sel.options[0].textContent='Auto · '+devZone().replace(/_/g,' ')},60000);
})();
// ---- JARVIS VOICE ---------------------------------------------------------
// Uses the voices installed in this browser/OS. A calm British male voice is
// picked by default; change it in the Control panel (saved in this browser).
var VOICE={v:null,list:[],piper:false,audio:null};
(function(){if(!window.speechSynthesis)return;var sel=$('vpick'),pref=/(Daniel|Ryan|George|Arthur|Oliver|Thomas|Alfie|UK English Male|en-GB.*Male)/i;
 function load(){var vs=speechSynthesis.getVoices()||[];if(!vs.length)return;VOICE.list=vs;var saved='';try{saved=localStorage.getItem('jarvis-voice')||''}catch(e){}
  sel.textContent='';vs.forEach(function(v,i){var o=document.createElement('option');o.value=v.name;o.textContent=v.name+' ('+v.lang+')';sel.appendChild(o)});
  var pick=vs.find(function(v){return v.name===saved})||vs.find(function(v){return pref.test(v.name)&&/en-GB/i.test(v.lang)})||vs.find(function(v){return pref.test(v.name)})||vs.find(function(v){return /en-GB/i.test(v.lang)})||vs.find(function(v){return /^en/i.test(v.lang)})||vs[0];
  VOICE.v=pick;sel.value=pick.name;if(VOICE.piperName)addPiper(saved);$('vnote').textContent=/en-GB/i.test(pick.lang)?'British voice selected.':'No British voice found on this device; using '+pick.name+'.'}
 function addPiper(saved){if(!sel.querySelector('option[value="__piper__"]')){var o=document.createElement('option');o.value='__piper__';o.textContent='Piper · '+VOICE.piperName+' (your server)';sel.insertBefore(o,sel.firstChild)}
  if(!saved||saved==='__piper__'){sel.value='__piper__';VOICE.piper=true;$('vnote').textContent='Piper voice from your server.'}}
 var cfg=window.JARVIS_CONFIG||{};
 if(cfg.ttsUrl){fetch(cfg.ttsUrl.replace(/\/$/,'')+'/health',{cache:'no-store'}).then(function(r){return r.ok?r.json():null}).then(function(h){if(h&&h.ok){VOICE.piperName=h.voice||'Piper';var saved='';try{saved=localStorage.getItem('jarvis-voice')||''}catch(e){}addPiper(saved)}}).catch(function(){})}
 load();speechSynthesis.onvoiceschanged=load;
 sel.addEventListener('change',function(){VOICE.piper=sel.value==='__piper__';$('vnote').textContent=VOICE.piper?'Piper voice from your server.':'Browser voice.';VOICE.v=VOICE.list.find(function(v){return v.name===sel.value})||null;try{localStorage.setItem('jarvis-voice',sel.value)}catch(e){}});
 $('vtest').addEventListener('click',function(){var on=$('sw-speak').classList.contains('on');if(!on)$('sw-speak').classList.add('on');speak('Good evening, sir. All systems are online.');if(!on)$('sw-speak').classList.remove('on')});
})();
function stopVoice(){if(VOICE.audio){try{VOICE.audio.pause()}catch(e){}VOICE.audio=null;VW.outEnd()}if(window.speechSynthesis)speechSynthesis.cancel()}
function speakPiper(t,fallback){var cfg=window.JARVIS_CONFIG||{};stopVoice();
 fetch(cfg.ttsUrl.replace(/\/$/,'')+'/tts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t})})
 .then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.blob()})
 .then(function(b){var a=new Audio(URL.createObjectURL(b));VOICE.audio=a;
   try{var c=VW.ctx(),src=c.createMediaElementSource(a),an=c.createAnalyser();an.fftSize=256;an.smoothingTimeConstant=.6;src.connect(an);an.connect(c.destination);VW.out(an)}catch(e){VW.speaking(true)}
   a.onended=a.onerror=function(){if(VOICE.audio===a)VOICE.audio=null;VW.outEnd();VW.speaking(false);URL.revokeObjectURL(a.src)};
   return a.play()})
 .catch(function(){VOICE.audio=null;VW.outEnd();fallback()})}
function speak(t){if(!$('sw-speak').classList.contains('on'))return;t=t.replace(/\(Demo[^)]*\)/g,'').trim();
 if(VOICE.piper&&(window.JARVIS_CONFIG||{}).ttsUrl){speakPiper(t,function(){speakBrowser(t)});return}speakBrowser(t)}
function speakBrowser(t){stopVoice();if(window.speechSynthesis){var u=new SpeechSynthesisUtterance(t.replace(/\(Demo[^)]*\)/g,''));if(VOICE.v){u.voice=VOICE.v;u.lang=VOICE.v.lang}u.rate=1.04;u.pitch=.92;u.onstart=function(){VW.speaking(true)};u.onboundary=function(){VW.word()};u.onend=u.onerror=function(){VW.speaking(false)};speechSynthesis.cancel();speechSynthesis.speak(u)}}
function reply(t){add('bot',t,'JARVIS');speak(t)}
function send(v){v=(v||inp.value).trim();if(!v)return;if(!via)via='TYPING';add('me',v,'YOU · WEB');act('YOU',v);inp.value='';setS('THINKING');setTimeout(function(){setS('PLANNING')},900);setTimeout(function(){setS('EXECUTING')},1800);setTimeout(function(){answer(v)},2700)}
// ---- BOT CONNECTION -------------------------------------------------------
// Set apiUrl in js/config.js to send messages to your own Jarvis backend.
// The page POSTs {"text": "..."} and expects JSON back: {"reply": "..."}.
// With apiUrl empty you get demo replies, so the page works with no backend.
function done(t,v){reply(t);act('JARVIS','Answered: '+v);setS('STANDBY');if($('sw-hands').classList.contains('on'))setTimeout(listen,1500)}
function answer(v){
 var cfg=window.JARVIS_CONFIG||{};
 if(!cfg.apiUrl){done('Received: "'+v+'". No backend is set in js/config.js, so this is a demo reply.',v);return}
 var h={'Content-Type':'application/json'};if(cfg.apiToken)h['Authorization']='Bearer '+cfg.apiToken;
 fetch(cfg.apiUrl,{method:'POST',headers:h,body:JSON.stringify({text:v})})
  .then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json()})
  .then(function(d){done(d.reply||'(empty reply)',v)})
  .catch(function(e){done('I could not reach the backend ('+e.message+').',v)})
}
inp.addEventListener('input',function(){if(on)return;var b=$('vs').textContent;if(b==='STANDBY'||b==='TYPING')setS(inp.value.trim()?'TYPING':'STANDBY')});
$('cform').addEventListener('submit',function(e){e.preventDefault();send()});
document.querySelectorAll('[data-cmd]').forEach(function(b){b.addEventListener('click',function(){via='TYPING';send(b.dataset.cmd)})});
$('scan').addEventListener('click',function(){add('me','/system scan','YOU · WEB');via='TYPING';setS('THINKING');setTimeout(function(){setS('PLANNING')},700);setTimeout(function(){setS('EXECUTING')},1400);act('LAB','System scan started.');setTimeout(function(){reply('Scan complete. All systems look normal. (Demo)');act('LAB','Scan complete. All normal.');setS('STANDBY')},2500)});
var SR=window.SpeechRecognition||window.webkitSpeechRecognition,rec=null,on=false;
// Voice input. Errors are shown in the chat so a failed mic never looks like "nothing happened".
var MICMSG={'not-allowed':'Microphone access is blocked here. If you are viewing this inside Claude, the preview does not allow the mic: open the self-hosted copy on http://localhost:8080 instead. Otherwise click the lock icon in the address bar and allow the microphone.',
 'service-not-allowed':'This browser does not allow speech recognition on this page. Try Chrome or Edge on http://localhost or an https address.',
 'audio-capture':'No microphone was found. Check that one is plugged in and selected in your system settings.',
 'network':'The browser could not reach its speech service. Check your internet connection.',
 'no-speech':'I did not hear anything. Tap the mic and try again.'};
function micFail(code){var t=MICMSG[code]||('Voice input failed ('+code+').');$('vstat').textContent='VOICE: '+code.toUpperCase();add('bot',t,'JARVIS');VW.stopMic();$('mic').classList.remove('rec');wv.classList.remove('live');on=false;setS('STANDBY')}
function listen(){
 if(!SR){micFail('unsupported');add('bot','Voice input needs Chrome, Edge or Safari. Firefox does not support it yet.','JARVIS');return}
 if(on){rec.stop();return}
 on=true;$('mic').classList.add('rec');setS('LISTENING');$('vstat').textContent='STARTING MIC…';
 var started=false,failed=false;
 rec=new SR();rec.lang='en-CA';rec.interimResults=true;
 rec.onstart=function(){started=true;wv.classList.add('live');VW.mic();$('vstat').textContent='LISTENING… SPEAK NOW'};
 rec.onresult=function(e){VW.heard();var s='';for(var i=0;i<e.results.length;i++)s+=e.results[i][0].transcript;inp.value=s;if(e.results[e.results.length-1].isFinal){$('vstat').textContent='';setTimeout(function(){send()},250)}};
 rec.onerror=function(e){if(e.error==='aborted')return;failed=true;micFail(e.error)};
 rec.onend=function(){on=false;VW.stopMic();$('mic').classList.remove('rec');wv.classList.remove('live');if(!failed&&$('vs').textContent==='LISTENING')setS('STANDBY');if(/LISTENING|STARTING/.test($('vstat').textContent))$('vstat').textContent=''};
 setTimeout(function(){if(on&&!started&&!failed){failed=true;try{rec.abort()}catch(x){}micFail('not-allowed')}},4000);
 try{rec.start()}catch(err){failed=true;micFail('not-allowed')}
}
$('mic').addEventListener('click',listen);
function counts(){var n=document.querySelectorAll('#apl .ap').length;$('np').textContent=n;$('pend').textContent=n+' PENDING';document.querySelector('.nb').textContent=n;$('lde').textContent=n?'WORKING · '+n+' NEED'+(n>1?'':'S')+' YOU':'ALL WORKING';$('ld').textContent=(6-(n?1:0))+'/6';if(!n){$('qmore').textContent='Nothing waiting on you.'}}
function resolve(row,ok){var who=row.querySelector('b').textContent,t=row.querySelector('.t').textContent;row.remove();var r=$('rs-'+who);if(r){r.textContent='WORKING';r.classList.remove('n')}act(who,(ok?'Approved: ':'Denied: ')+t);reply((ok?'Approved: ':'Denied: ')+t+'. (Demo: nothing ran.)');counts()}
document.querySelectorAll('#apl .ap').forEach(function(r){r.querySelector('.ok').addEventListener('click',function(){resolve(r,true)});r.querySelector('.dn').addEventListener('click',function(){resolve(r,false)})});
document.querySelectorAll('.sw').forEach(function(s){s.addEventListener('click',function(){s.classList.toggle('on');var o=s.classList.contains('on'),n=s.firstChild.textContent;act('JARVIS',n.charAt(0)+n.slice(1).toLowerCase()+(o?' on.':' off.'));if(s.id==='sw-auto'&&o){document.querySelectorAll('#apl .ap').forEach(function(r){var lvl=r.querySelector('.s i');if(!lvl.classList.contains('h'))resolve(r,true)});reply('Auto-approve is on for low and medium items. High-risk items still wait for you. (Demo)')}})});
var stopped=false;$('estop').addEventListener('click',function(){stopped=!stopped;document.body.classList.toggle('paused',stopped);this.classList.toggle('off',stopped);this.textContent=stopped?'⏻ RESUME ALL SYSTEMS':'⏻ EMERGENCY STOP';$('sysst').textContent=stopped?'HALTED':'ONLINE';act('JARVIS',stopped?'All modules halted.':'All modules resumed.',stopped);reply(stopped?'All modules halted. (Demo)':'All modules resumed. (Demo)')});
$('tctl').addEventListener('click',function(){reply('Manual control is yours. I\'ll wait for your commands. (Demo)');act('JARVIS','Manual control handed to you.')});
setS('STANDBY');
// ---- HOLOGRAPHIC MODE + BOOT SCREEN ------------------------------------------
// Holographic mode makes panels see-through and glowing, adds scanlines and a
// slow scan beam, and tilts the side columns toward you; they follow the mouse
// a little on large screens. The boot screen runs a short startup sequence
// built from the real state of the page. Both can be switched off in Control.
(function(){
 function store(k,v){try{localStorage.setItem(k,v)}catch(e){}}
 var holo=$('sw-holo'),boot=$('sw-boot');
 holo.classList.toggle('on',document.body.classList.contains('holo'));
 var bootOn=true;try{bootOn=localStorage.getItem('jarvis-boot')!=='off'}catch(e){}boot.classList.toggle('on',bootOn);
 holo.addEventListener('click',function(){var on=holo.classList.contains('on');document.body.classList.toggle('holo',on);store('jarvis-holo',on?'on':'off')});
 boot.addEventListener('click',function(){store('jarvis-boot',boot.classList.contains('on')?'on':'off')});
 var sh=document.querySelector('.shell');
 document.addEventListener('mousemove',function(e){if(!document.body.classList.contains('holo')||window.innerWidth<1200)return;
  var x=e.clientX/window.innerWidth-.5,y=e.clientY/window.innerHeight-.5;sh.style.setProperty('--ry',(x*4).toFixed(2)+'deg');sh.style.setProperty('--rx',(-y*3).toFixed(2)+'deg')});
 document.addEventListener('mouseleave',function(){sh.style.setProperty('--ry','0deg');sh.style.setProperty('--rx','0deg')});

 var B=$('boot');if(!B||B.hidden)return;
 var log=$('blog'),bar=$('bbar'),pct=$('bpct'),done=$('bdone'),finished=false,timers=[];
 var news=window.NEWS_SNAPSHOT&&window.NEWS_SNAPSHOT.countries?Object.keys(window.NEWS_SNAPSHOT.countries).length:0;
 var zone='UTC';try{zone=Intl.DateTimeFormat().resolvedOptions().timeZone}catch(e){}
 var mods=document.querySelectorAll('.ros').length,pend=document.querySelectorAll('#apl .ap').length;
 var steps=[['Initializing core systems','OK'],['Loading '+mods+' modules','OK'],['Linking Discord and Telegram','OK'],['Calibrating voice and speech','READY'],['Syncing clock: '+zone.replace(/_/g,' '),'OK'],['Opening world news feed: '+news+' countries','OK'],['Checking home lab sensors','OK'],['Approvals waiting',pend+' PENDING',1],['Rendering holographic interface','OK']];
 function line(t,r,w){var d=document.createElement('div');d.textContent='> '+t+' ';var sp=document.createElement('span');if(w)sp.className='w';sp.textContent='['+r+']';d.appendChild(sp);log.appendChild(d);log.scrollTop=log.scrollHeight}
 function finish(){if(finished)return;finished=true;timers.forEach(clearTimeout);bar.style.width='100%';pct.textContent='100%';
  var h=new Date().getHours();try{h=+new Intl.DateTimeFormat('en-US',{hour:'2-digit',hourCycle:'h23',timeZone:zone}).format(new Date())%24}catch(e){}
  done.textContent='ALL SYSTEMS ONLINE · GOOD '+(h<12?'MORNING':h<18?'AFTERNOON':'EVENING')+', SIR';
  timers.push(setTimeout(function(){B.classList.add('out');document.documentElement.classList.remove('booting');setTimeout(function(){B.hidden=true},750);if(window.jvAct)jvAct('JARVIS','Boot sequence complete.')},900))}
 steps.forEach(function(s,i){timers.push(setTimeout(function(){line(s[0],s[1],s[2]);var v=Math.round((i+1)/steps.length*100);bar.style.width=v+'%';pct.textContent=v+'%';if(i===steps.length-1)finish()},240+i*280))});
 function skip(){if(!finished){steps.forEach(function(s){});finish()}}
 B.addEventListener('click',skip);document.addEventListener('keydown',function k(){skip();document.removeEventListener('keydown',k)});
})();
// ---- PARTICLE CORE ----------------------------------------------------------
// A glowing particle sphere drawn on a canvas: a shell of embers and short
// streaks, a bright swirling centre, orbiting arcs and two HUD bars. It uses
// the palette colours, spins faster while Jarvis is thinking, pulses while
// listening, and freezes with the emergency stop. The SVG ring stays as the
// fallback if the canvas can't run.
(function(){
 var cv=$('corecv');if(!cv||!cv.getContext)return;var ctx=cv.getContext('2d');if(!ctx)return;
 var box=cv.parentNode;box.classList.add('live');
 var R=Math.random,TAU=Math.PI*2,shell=[],inner=[],arcs=[],i;
 for(i=0;i<2400;i++){var u=R()*2-1,th=R()*TAU,s=Math.sqrt(1-u*u),r=R()<.75?.86+R()*.14:.45+R()*.45;
  shell.push({x:s*Math.cos(th)*r,y:u*r,z:s*Math.sin(th)*r,st:R()<.38?.04+R()*.14:0,b:.45+R()*.55,tw:R()*TAU})}
 for(i=0;i<420;i++){var a=R()*TAU,rr=Math.pow(R(),1.6)*.36;inner.push({a:a,r:rr,y:(R()-.5)*.22*(1-rr),sp:.6+R()*1.6,b:R()})}
 for(i=0;i<9;i++)arcs.push({tx:(R()-.5)*1.8,tz:(R()-.5)*1.8,r:i<3?.18+R()*.2:.6+R()*.45,s0:R()*TAU,span:.8+R()*2.2,sp:(R()<.5?-1:1)*(i<3?1.2+R():.15+R()*.5),w:i<3?1.4:.8+R()*1.4});
 var col={a:[255,138,61],b:[255,210,176]},cf=0;
 function rgb(v){v=(v||'').trim();if(v[0]!=='#')return null;if(v.length===4)v='#'+v[1]+v[1]+v[2]+v[2]+v[3]+v[3];var n=parseInt(v.slice(1),16);return[n>>16&255,n>>8&255,n&255]}
 function readCol(){var cs=getComputedStyle(document.documentElement);col.a=rgb(cs.getPropertyValue('--a'))||col.a;col.b=rgb(cs.getPropertyValue('--a2'))||col.b}
 function c(k,al){var v=col[k];return'rgba('+v[0]+','+v[1]+','+v[2]+','+al.toFixed(3)+')'}
 var W=0,H=0,dpr=1,rot=0,spd=.25,last=0,t0=performance.now();
 function size(){var r=cv.getBoundingClientRect();dpr=Math.min(window.devicePixelRatio||1,2);if(Math.round(r.width*dpr)!==W){W=cv.width=Math.round(r.width*dpr);H=cv.height=Math.round(r.height*dpr)}}
 var TILT=.38,ct=Math.cos(TILT),stl=Math.sin(TILT);
 function proj(x,y,z,ang,S,cx,cy){var ca=Math.cos(ang),sa=Math.sin(ang),X=x*ca+z*sa,Z=-x*sa+z*ca,Y=y*ct-Z*stl;Z=y*stl+Z*ct;return[cx+X*S,cy+Y*S,Z]}
 function frame(now){
  requestAnimationFrame(frame);
  if(document.body.classList.contains('paused')){last=now;return}
  var dt=Math.min((now-(last||now))/1000,.05);last=now;size();if(!W)return;
  if(cf++%30===0)readCol();
  var st=($('vs')&&$('vs').textContent)||'STANDBY',busy=/THINKING|PLANNING|EXECUTING/.test(st),lis=st==='LISTENING',tsec=(now-t0)/1000;
  spd+=((busy?1.1:lis?.5:.22)-spd)*Math.min(1,dt*2);rot+=spd*dt;
  var cx=W/2,cy=H/2,S=Math.min(W,H)*.36*(1+.09*(window.JV_LEVEL||0));
  ctx.globalCompositeOperation='source-over';ctx.clearRect(0,0,W,H);
  // haze
  var g=ctx.createRadialGradient(cx,cy,S*.1,cx,cy,S*1.35);g.addColorStop(0,c('a',.3));g.addColorStop(.7,c('a',.08));g.addColorStop(1,c('a',0));ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
  ctx.globalCompositeOperation='lighter';
  // outer faint ring
  ctx.strokeStyle=c('a',.12);ctx.lineWidth=1.2*dpr;ctx.beginPath();ctx.arc(cx,cy,S*1.18,0,TAU);ctx.stroke();
  // orbiting arcs
  arcs.forEach(function(a){var s0=a.s0+tsec*a.sp,pts=[];for(var k=0;k<=36;k++){var q=s0+a.span*k/36,x=Math.cos(q)*a.r,y=Math.sin(q)*a.r*Math.cos(a.tx),z=Math.sin(q)*a.r*Math.sin(a.tx);var x2=x*Math.cos(a.tz)-y*Math.sin(a.tz),y2=x*Math.sin(a.tz)+y*Math.cos(a.tz);pts.push(proj(x2,y2,z,rot*.6,S,cx,cy))}
   ctx.beginPath();pts.forEach(function(p,k){if(k===0)ctx.moveTo(p[0],p[1]);else ctx.lineTo(p[0],p[1])});ctx.lineWidth=a.w*4*dpr;ctx.strokeStyle=c('a',.1);ctx.stroke();ctx.lineWidth=a.w*dpr;ctx.strokeStyle=c('b',.6);ctx.stroke()});
  // shell embers and streaks
  for(var j=0,lim=W<520*dpr?1200:shell.length;j<lim;j++){var p=shell[j],P=proj(p.x,p.y,p.z,rot,S,cx,cy),d=(P[2]+1)/2,rr=Math.hypot(P[0]-cx,P[1]-cy)/S,edge=Math.min(1,Math.max(0,(rr-.55)/.4)),al=Math.min(1,(.18+.7*d+.6*edge)*p.b*(.75+.25*Math.sin(tsec*3+p.tw)));
   if(p.st){var Q=proj(p.x,p.y,p.z,rot+p.st,S,cx,cy);ctx.beginPath();ctx.moveTo(P[0],P[1]);ctx.lineTo(Q[0],Q[1]);ctx.lineWidth=(2.5+2*d)*dpr;ctx.strokeStyle=c('a',al*.18);ctx.stroke();ctx.lineWidth=(.8+d)*dpr;ctx.strokeStyle=c(d>.6||edge>.6?'b':'a',al);ctx.stroke()}
   else{var z=(1+1.8*d)*dpr;ctx.fillStyle=c('a',al*.2);ctx.fillRect(P[0]-z*1.5,P[1]-z*1.5,z*3,z*3);ctx.fillStyle=c(d>.7||edge>.6?'b':'a',al);ctx.fillRect(P[0]-z/2,P[1]-z/2,z,z)}}
  // inner swirl
  for(j=0;j<inner.length;j++){var n=inner[j],an=n.a+tsec*n.sp*(busy?2.2:1),P2=proj(Math.cos(an)*n.r,n.y,Math.sin(an)*n.r,rot*1.4,S,cx,cy),z2=(1+2*n.b)*dpr;ctx.fillStyle=c('b',.35+.5*n.b);ctx.fillRect(P2[0]-z2/2,P2[1]-z2/2,z2,z2)}
  var g2=ctx.createRadialGradient(cx,cy,0,cx,cy,S*.42);g2.addColorStop(0,c('b',busy?.95:.75));g2.addColorStop(.35,c('a',.3));g2.addColorStop(1,c('a',0));ctx.fillStyle=g2;ctx.beginPath();ctx.arc(cx,cy,S*.42,0,TAU);ctx.fill();
  // HUD bars
  ctx.globalCompositeOperation='source-over';ctx.lineWidth=2*dpr;
  var bx=W*.04,by=H*.06,bw=W*.62;ctx.strokeStyle=c('a',.55);ctx.beginPath();ctx.moveTo(bx,by);ctx.lineTo(bx+bw,by);ctx.stroke();
  ctx.fillStyle=c('a',.25);ctx.fillRect(bx,by+5*dpr,bw*(.55+.25*Math.sin(tsec*.7)),3*dpr);
  ctx.fillStyle=c('b',.8);ctx.fillRect(bx+bw-28*dpr,by-7*dpr,20*dpr,5*dpr);
  ctx.strokeStyle=c('a',.4);ctx.beginPath();ctx.moveTo(0,H*.27);ctx.lineTo(W*.24,H*.27);ctx.stroke();
  ctx.beginPath();ctx.moveTo(W*.06,H*.2);ctx.lineTo(W*.06,H*.92);ctx.strokeStyle=c('a',.15);ctx.stroke();
 }
 readCol();requestAnimationFrame(frame);
})();
// ---- GLOBAL NEWS MAP ------------------------------------------------------
// Every country in WORLD is drawn and hoverable. Countries with headlines are
// brighter and get a marker. Live data comes from data/news.json when the news
// worker is running; otherwise the built-in snapshot is used.
(function(){
 var W=window.WORLD||{},svg=$('wsvg'),NS='http://www.w3.org/2000/svg',data=null,keys=[],cur=-1,hov=false;
 var paths={};Object.keys(W).forEach(function(c){var p=document.createElementNS(NS,'path');p.setAttribute('d',W[c].d);p.setAttribute('class','cty');p.dataset.c=c;svg.appendChild(p);paths[c]=p});
 var mkg=document.createElementNS(NS,'g');svg.appendChild(mkg);
 function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
 function headline(it){if(it.link&&/^https?:\/\//.test(it.link)){var a=el('a',null,it.title);a.href=it.link;a.target='_blank';a.rel='noopener noreferrer';return a}return document.createTextNode(it.title)}
 function show(c){
  Object.keys(paths).forEach(function(k){paths[k].classList.toggle('on',k===c)});
  [].forEach.call(mkg.children,function(m){m.classList.toggle('on',m.dataset.c===c)});
  [].forEach.call(document.querySelectorAll('#nscroll .fi'),function(f){f.classList.toggle('on',f.dataset.c===c)});
  var w=W[c],n=data&&data.countries[c];$('wtc').textContent=(w?w.n:c).toUpperCase();$('wts').textContent=n?n.source:'';
  var l=$('wlist');l.textContent='';
  if(n){n.items.slice(0,3).forEach(function(it){var d=el('div');d.appendChild(headline(it));l.appendChild(d)})}
  else{var fs=(window.FEED_SOURCES||{})[c];l.textContent=fs?'No headlines from '+fs+' yet. The self-hosted version fetches them every 30 minutes; this preview only has the outlets Claude could read.':'No local outlet set up for this country yet. Add one in data/feeds.json.'}
 }
 function render(d){
  data=d;keys=Object.keys(d.countries).filter(function(k){return W[k]});
  Object.keys(paths).forEach(function(k){paths[k].classList.toggle('has',keys.indexOf(k)>=0)});
  mkg.textContent='';
  keys.forEach(function(k){var g=document.createElementNS(NS,'g');g.setAttribute('class','mk');g.dataset.c=k;g.setAttribute('transform','translate('+(W[k].x+.4)+' '+(W[k].y+.4)+')');
   g.innerHTML='<circle r="3" class="halo"/><circle r=".9" class="pt"/>';mkg.appendChild(g)});
  var sc=$('nscroll');sc.textContent='';
  for(var rep=0;rep<2;rep++)keys.forEach(function(k){var n=d.countries[k],f=el('div','fi');f.dataset.c=k;f.appendChild(el('b',null,W[k].n.toUpperCase()));var sp=el('span');sp.appendChild(headline(n.items[0]));sp.appendChild(el('small',null,n.source));f.appendChild(sp);
   f.addEventListener('mouseenter',function(){hov=true;show(k)});f.addEventListener('mouseleave',function(){hov=false});f.addEventListener('click',function(e){if(e.target.closest('a'))return;hov=true;show(k);setTimeout(function(){hov=false},8000)});sc.appendChild(f)});
  sc.style.animationDuration=Math.max(30,keys.length*5)+'s';
  var t=d.updated||'';$('nmeta').textContent=keys.length+' COUNTRIES · LOCAL OUTLETS · UPDATED '+t.replace('T',' ').toUpperCase();
  cur=-1;if(keys.length)show(keys[0]);
 }
 svg.addEventListener('mouseover',function(e){var c=e.target.dataset&&e.target.dataset.c||(e.target.parentNode&&e.target.parentNode.dataset&&e.target.parentNode.dataset.c);if(c){hov=true;show(c)}});
 svg.addEventListener('mouseleave',function(){hov=false});
 svg.addEventListener('click',function(e){var c=e.target.dataset&&e.target.dataset.c;if(c)show(c)});
 setInterval(function(){if(hov||!keys.length||document.body.classList.contains('paused'))return;cur=(cur+1)%keys.length;show(keys[cur])},4000);
 render(window.NEWS_SNAPSHOT||{countries:{}});
 function live(){fetch('data/news.json',{cache:'no-store'}).then(function(r){return r.ok?r.json():null}).then(function(d){if(d&&d.countries&&Object.keys(d.countries).length)render(d)}).catch(function(){})}
 live();setInterval(live,15*60*1000);
})();
// ---- SYSTEM RESOURCES -----------------------------------------------------
// Demo values drift on their own. When data/stats.json exists (written by the
// stats agent), real numbers replace them. Network bar is scaled to NET_MAX_MBPS.
(function(){
 var NET_MAX_MBPS=100,hist={},live=false,demo={cpu:24,ram:58,disk:41,net:12,gpu:31};
 function fmtNet(m){return m>=100?Math.round(m)+' Mb/s':m.toFixed(1)+' Mb/s'}
 function setR(k,pct,val,detail){pct=Math.max(0,Math.min(100,pct));var h=hist[k]=(hist[k]||[]).concat(pct).slice(-40);
  $('rv-'+k).textContent=val;if(detail!=null)$('rd-'+k).textContent=detail;
  var b=$('rb-'+k);b.firstChild.style.width=pct+'%';b.classList.toggle('hi',pct>=80);
  $('rp-'+k).setAttribute('points',h.map(function(v,i){return(i+40-h.length)+','+(19-v*.18).toFixed(1)}).join(' '))}
 function tickDemo(){if(live||document.body.classList.contains('paused'))return;
  Object.keys(demo).forEach(function(k){demo[k]=Math.max(3,Math.min(97,demo[k]+(Math.random()-.5)*(k==='disk'?.4:k==='net'?14:8)))});
  setR('cpu',demo.cpu,Math.round(demo.cpu)+'%');setR('ram',demo.ram,Math.round(demo.ram)+'%');setR('disk',demo.disk,Math.round(demo.disk)+'%');
  var mb=demo.net*NET_MAX_MBPS/100;setR('net',demo.net,'↓ '+fmtNet(mb)+'  ↑ '+fmtNet(mb*.3));setR('gpu',demo.gpu,Math.round(demo.gpu)+'%','sample GPU')}
 function apply(s){live=true;$('rsrc').textContent='LIVE';
  if(s.cpu)setR('cpu',s.cpu.pct,Math.round(s.cpu.pct)+'%',s.cpu.cores+' cores');
  if(s.ram)setR('ram',s.ram.pct,Math.round(s.ram.pct)+'%',s.ram.used_gb+' of '+s.ram.total_gb+' GB');
  if(s.disk)setR('disk',s.disk.pct,Math.round(s.disk.pct)+'%',s.disk.used_gb+' of '+s.disk.total_gb+' GB');
  if(s.net){var t=s.net.rx_mbps+s.net.tx_mbps;setR('net',t/NET_MAX_MBPS*100,'↓ '+fmtNet(s.net.rx_mbps)+'  ↑ '+fmtNet(s.net.tx_mbps),'down / up')}
  if(s.gpu)setR('gpu',s.gpu.pct,Math.round(s.gpu.pct)+'%',s.gpu.name);else{$('rv-gpu').textContent='n/a';$('rd-gpu').textContent='no GPU found'}}
 function poll(){fetch('data/stats.json',{cache:'no-store'}).then(function(r){return r.ok?r.json():null}).then(function(s){if(s)apply(s)}).catch(function(){})}
 tickDemo();setInterval(tickDemo,2000);poll();setInterval(poll,3000);
})();
})();
