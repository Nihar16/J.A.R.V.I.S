/* J.A.R.V.I.S UI behaviour. The network itself is js/scene.js; this file tells it what to do.
 * Sections: palette, clock + schedule countdown, panels, voice states,
 * chat (send/answer), voice input (listen), approvals (resolve/counts),
 * switches, emergency stop, boot screen, news, system resources.
 * Demo-only actions say "(Demo)" in their reply: replace those with calls to
 * your backend when you wire it up.
 * Voice input uses the browser's Web Speech API. In Chrome and Edge the
 * audio is sent to the browser maker's speech service, so it is not fully
 * offline. The mic only works on https:// or http://localhost.
 */
(function(){
function $(i){return document.getElementById(i)}
// If js/scene.js can't run at all, the page still works: the regions become a plain list.
var NET=window.NET||(function(){var n=function(){};document.body.classList.add('plain');return{open:n,ignite:n,focus:n,use:n,mood:n,waiting:n,halt:n,tint:n}})();
// A region lights up when Jarvis uses one of its tools. Added a tool? Put its name here.
var REGION_TOOLS={
 memory:'remember forget take_note read_notes add_to_list show_list check_off',
 calendar:'list_events create_event delete_event set_reminder set_place_reminder list_reminders cancel_reminder set_timer get_datetime',
 inbox:'check_email read_email draft_email send_email reply_to_email',
 home:'list_devices device_status control_device set_light set_temperature announce which_room',
 music:'play_music music_control now_playing follow_me',
 world:'morning_briefing get_weather lookup web_search open_website',
 systems:'system_info run_command open_app'};
function regionOf(tool){for(var k in REGION_TOOLS)if(REGION_TOOLS[k].split(' ').indexOf(tool)>=0)return k;return null}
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
function pal(name){var c=P[name]||P.ember,r=document.documentElement.style;r.setProperty('--a',c[0]);r.setProperty('--a2',c[1]);r.setProperty('--dim',c[2]);document.querySelectorAll('.pb').forEach(function(x){var on=x.dataset.p===name;x.classList.toggle('on',on);x.setAttribute('aria-pressed',on)});try{localStorage.setItem('jarvis-palette',name)}catch(e){}NET.tint(c[0],c[1])}
document.querySelectorAll('.pb').forEach(function(b){b.addEventListener('click',function(){pal(b.dataset.p)})});
var saved='ember';try{saved=localStorage.getItem('jarvis-palette')||'ember'}catch(e){}pal(saved);
var rows=[].slice.call(document.querySelectorAll('.sch'));
function tick(){var d=new Date();
 var z=TZ.mode==='auto'?devZone():TZ.mode;if(z!==TZ.zone){var old=TZ.zone;TZ.zone=z;if(old&&window.jvAct)jvAct('JARVIS','Time zone changed to '+z.replace(/_/g,' ')+'.')}
 var dp=parts(d,{weekday:'short',day:'numeric',month:'short',year:'numeric',timeZoneName:'short'});
 if(TZ.abbr&&dp.timeZoneName!==TZ.abbr&&window.jvAct)jvAct('JARVIS','Clock now on '+dp.timeZoneName+'.');TZ.abbr=dp.timeZoneName;
 $('clk').textContent=t12(d);$('dte').textContent=dp.weekday+' '+dp.day+' '+dp.month+' '+dp.year+' '+dp.timeZoneName;$('clk').title=$('dte').textContent;$('dte').title=TZ.zone+(TZ.mode==='auto'?' (auto)':' (fixed)');
 var hm=hms(d),h=hm[0]+hm[1]/60;
 $('tod').textContent=hm[0]<12?'morning':hm[0]<18?'afternoon':'evening';
 var nx=rows.find(function(r){return +r.dataset.h>h})||rows[0];rows.forEach(function(r){r.classList.toggle('now',r===nx)});
 var nowS=hm[0]*3600+hm[1]*60+hm[2],tgt=Math.round(+nx.dataset.h*3600),s=(tgt-nowS+86400)%86400||86400;
 $('nxn').textContent=nx.children[1].textContent;$('cd').textContent=(s>=3600?Math.floor(s/3600)+'h ':'')+p(Math.floor(s%3600/60))+'m '+p(s%60)+'s'}
tick();setInterval(tick,1000);
var wv=$('wave');for(var i=0;i<24;i++){wv.appendChild(document.createElement('i'))}
// ---- VOICE WAVEFORM -------------------------------------------------------
// Bars follow real sound. While the mic is on they show your voice from the
// microphone (Web Audio analyser). While Jarvis speaks they follow its speech,
// word by word. The browser can't hand speech output to the page as audio, so
// Jarvis's side is driven by its word timings rather than the actual sound.
// When nothing is talking the line sits almost flat. window.JV_LEVEL (0..1)
// is shared with the core (js/scene.js) so it swells with the voice too.
var VW=(function(){
 var bars=[].slice.call(wv.children),n=bars.length,mode='idle',drawn=[],an=null,buf=null,stream=null,actx=null,env=0,lastB=0,ph=0,cur=new Array(n).fill(0);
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
  else{for(i=0;i<n;i++)target[i]=.06}
  for(i=0;i<n;i++){cur[i]+=(target[i]-cur[i])*.45;var h=Math.max(.06,Math.min(1,cur[i])).toFixed(2);if(h!==drawn[i])bars[i].style.transform='scaleY('+(drawn[i]=h)+')'}
  window.JV_LEVEL+=(lvl-window.JV_LEVEL)*.3}
 requestAnimationFrame(loop);
 return{ctx:ctx,out:function(a){an=a;buf=new Uint8Array(a.frequencyBinCount);mode='out';wv.classList.add('speak');talking(true)},outEnd:function(){if(mode==='out'){mode='idle';an=null}wv.classList.remove('speak');talking(false)},mic:startMic,stopMic:stopMic,speaking:function(on){mode=on?'tts':(mode==='tts'?'idle':mode);wv.classList.toggle('speak',!!on);talking(!!on);if(on)bump(.8)},word:function(){bump(.75+Math.random()*.25)},heard:function(){if(mode==='mic-sim')bump(.8)}};
})();
var states=document.querySelectorAll('#states div');
// What Jarvis is doing, shown in the pill at the top, in the Conversation panel and by the core.
// Order of a request: TYPING or LISTENING (input), then THINKING -> PLANNING -> EXECUTING.
// Earlier steps get a tick, the unused input mode is dimmed. STANDBY clears everything.
var ORDER=['TYPING','LISTENING','THINKING','PLANNING','EXECUTING'],via=null,state='STANDBY',speaking=false,stopped=false;
var SAY={STANDBY:'Standing by',TYPING:'Typing',LISTENING:'Listening',THINKING:'Thinking',PLANNING:'Planning',EXECUTING:'Doing it',SPEAKING:'Speaking',HALTED:'Halted'};
function pill(){var s=stopped?'HALTED':speaking&&state==='STANDBY'?'SPEAKING':state;$('pstate').textContent=SAY[s];document.querySelector('.pill').dataset.state=s}
function talking(on){speaking=on;pill()}
function setS(s){state=s;var i=ORDER.indexOf(s);if(s==='TYPING'||s==='LISTENING')via=s;if(s==='STANDBY')via=null;
 states.forEach(function(d){var k=ORDER.indexOf(d.dataset.s),inp=k<2;
  d.classList.toggle('on',d.dataset.s===s);
  d.classList.toggle('done',i>1&&(inp?d.dataset.s===via:k<i));
  d.classList.toggle('skip',i>1&&inp&&via&&d.dataset.s!==via)});
 NET.mood(s);pill()}
function now(){return t12(new Date(),true)}
window.jvAct=function(a,b,c){act(a,b,c)};
function act(who,txt,w){var a=document.createElement('div');a.className='ai'+(w?' w':'');a.innerHTML='<span class="t"></span><b></b><span></span>';a.children[0].textContent=now();a.children[1].textContent=who;a.children[2].textContent=txt;$('act').insertBefore(a,$('act').firstChild)}
var log=$('chatlog'),inp=$('cin');
function add(cls,txt,who){var d=new Date(),m=document.createElement('div');m.className='msg '+cls;m.textContent=txt;var me=document.createElement('div');me.className='meta';me.textContent=who+', '+t12(d);m.appendChild(me);log.appendChild(m);if(m.offsetParent)m.scrollIntoView({block:'nearest'});caption(txt,cls==='me')}
// The talk bar shows the latest line; everything said so far is in the Conversation panel.
function caption(t,you){$('greet').hidden=true;var c=$('cap');c.hidden=false;c.className=you?'you':'';c.textContent=t;c.scrollTop=0}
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
function reply(t){add('bot',t,'Jarvis');speak(t)}
var open=0;                                                // messages still waiting for an answer
function send(v){v=(v||inp.value).trim();if(!v)return;if(!via)via='TYPING';add('me',v,'You');act('YOU',v);inp.value='';open++;setS('THINKING');setTimeout(function(){if(open&&state==='THINKING')setS('PLANNING')},900);answer(v)}
// ---- BOT CONNECTION -------------------------------------------------------
// Set apiUrl in js/config.js to send messages to your own Jarvis backend.
// The page POSTs {"text": "..."} and expects JSON back: {"reply": "..."}.
// webserver.py answers line by line instead (application/x-ndjson): {"tool": "list_events"} the
// moment Jarvis uses something, which lights up its region, and {"reply": "..."} at the end.
// With apiUrl empty you get demo replies, so the page works with no backend.
function done(t,v){open--;reply(t);act('JARVIS','Answered: '+v);if(!open){setS('STANDBY');if($('sw-hands').classList.contains('on'))setTimeout(listen,1500)}}
function used(tool){var r=regionOf(tool);setS('EXECUTING');if(r)NET.use(r,3.5);act(r?label(r):'JARVIS','Used '+String(tool).replace(/_/g,' ')+'.')}
function label(id){var n=document.querySelector('.node[data-open="'+id+'"] b');return n?n.textContent:id.toUpperCase()}
function link(t){$('plink').textContent=t;$('plink').hidden=!t}
function lines(r,each){var rd=r.body.getReader(),dec=new TextDecoder(),buf='';
 return rd.read().then(function step(p){buf+=p.done?dec.decode():dec.decode(p.value,{stream:true});var l=buf.split('\n');buf=p.done?'':l.pop();l.forEach(function(x){if(x.trim())each(JSON.parse(x))});return p.done?null:rd.read().then(step)})}
function answer(v){
 var cfg=window.JARVIS_CONFIG||{};
 if(!cfg.apiUrl){setTimeout(function(){done('Received: "'+v+'". No backend is set in js/config.js, so this is a demo reply.',v)},2200);return}
 var h={'Content-Type':'application/json','Accept':'application/x-ndjson, application/json'};if(cfg.apiToken)h['Authorization']='Bearer '+cfg.apiToken;
 fetch(cfg.apiUrl,{method:'POST',headers:h,body:JSON.stringify({text:v})})
  .then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);
   if(!/ndjson/.test(r.headers.get('Content-Type')||''))return r.json();
   var last=null;return lines(r,function(m){if(m.tool)used(m.tool);if('reply' in m)last=m}).then(function(){if(!last)throw new Error('the answer was cut off');return last})})
  .then(function(d){link('Live');done(d.reply||'(empty reply)',v)})
  .catch(function(e){link('Offline');done('I could not reach the backend ('+e.message+').',v)})
}
// The word in the pill: Live when Jarvis's brain answers, Offline when it doesn't, Demo without a backend.
(function(){var url=(window.JARVIS_CONFIG||{}).apiUrl;if(!url)return;link('');
 function check(){fetch(url.replace(/chat\/?$/,'health'),{cache:'no-store'}).then(function(r){if(r.ok)link('Live');else if(r.status!==404)link('Offline')}).catch(function(){link('Offline')})}
 if(/chat\/?$/.test(url)){check();setInterval(check,60000)}
})();
inp.addEventListener('input',function(){if(on)return;if(state==='STANDBY'||state==='TYPING')setS(inp.value.trim()?'TYPING':'STANDBY')});
$('cform').addEventListener('submit',function(e){e.preventDefault();send()});
document.querySelectorAll('[data-cmd]').forEach(function(b){b.addEventListener('click',function(){via='TYPING';send(b.dataset.cmd)})});
document.querySelectorAll('[data-fill]').forEach(function(b){b.addEventListener('click',function(){inp.value=b.dataset.fill;inp.focus();setS('TYPING')})});   // you finish the sentence
$('scan').addEventListener('click',function(){add('me','/system scan','You');via='TYPING';setS('THINKING');setTimeout(function(){setS('PLANNING')},700);setTimeout(function(){setS('EXECUTING');NET.use('systems',2)},1400);act('LAB','System scan started.');setTimeout(function(){reply('Scan complete. All systems look normal. (Demo)');act('LAB','Scan complete. All normal.');setS('STANDBY')},2500)});
var SR=window.SpeechRecognition||window.webkitSpeechRecognition,rec=null,on=false;
// Voice input. Errors are shown in the chat so a failed mic never looks like "nothing happened".
var MICMSG={'not-allowed':'Microphone access is blocked here. If you are viewing this inside Claude, the preview does not allow the mic: open the self-hosted copy on http://localhost:8080 instead. Otherwise click the lock icon in the address bar and allow the microphone.',
 'service-not-allowed':'This browser does not allow speech recognition on this page. Try Chrome or Edge on http://localhost or an https address.',
 'audio-capture':'No microphone was found. Check that one is plugged in and selected in your system settings.',
 'network':'The browser could not reach its speech service. Check your internet connection.',
 'no-speech':'I did not hear anything. Tap the mic and try again.'};
function micFail(code){var t=MICMSG[code]||('Voice input failed ('+code+').');$('vstat').textContent='';add('bot',t,'Jarvis');VW.stopMic();$('mic').classList.remove('rec');wv.classList.remove('live');on=false;setS('STANDBY')}
function listen(){
 if(!SR){micFail('unsupported');add('bot','Voice input needs Chrome, Edge or Safari. Firefox does not support it yet.','Jarvis');return}
 if(on){rec.stop();return}
 on=true;$('mic').classList.add('rec');setS('LISTENING');$('vstat').textContent='Starting the mic…';
 var started=false,failed=false;
 rec=new SR();rec.lang='en-CA';rec.interimResults=true;
 rec.onstart=function(){started=true;wv.classList.add('live');VW.mic();$('vstat').textContent='';caption('Go ahead, I\u2019m listening.')};
 rec.onresult=function(e){VW.heard();var s='';for(var i=0;i<e.results.length;i++)s+=e.results[i][0].transcript;inp.value=s;caption(s,true);if(e.results[e.results.length-1].isFinal){$('vstat').textContent='';setTimeout(function(){send()},250)}};
 rec.onerror=function(e){if(e.error==='aborted')return;failed=true;micFail(e.error)};
 rec.onend=function(){on=false;VW.stopMic();$('mic').classList.remove('rec');wv.classList.remove('live');if(!failed&&state==='LISTENING')setS('STANDBY');$('vstat').textContent=''};
 setTimeout(function(){if(on&&!started&&!failed){failed=true;try{rec.abort()}catch(x){}micFail('not-allowed')}},4000);
 try{rec.start()}catch(err){failed=true;micFail('not-allowed')}
}
$('mic').addEventListener('click',listen);
function counts(){var n=document.querySelectorAll('#apl .ap').length,w=document.querySelector('.wait');$('np').textContent=n;$('pend').textContent=n+' PENDING';document.querySelectorAll('.nb').forEach(function(b){b.textContent=n});
 w.classList.toggle('clear',!n);w.setAttribute('aria-label',n+' waiting on you');$('ld').textContent=(6-(n?1:0))+'/6';if(!n)$('qmore').textContent='Nothing waiting on you.';if(document.querySelector('.mod.on[data-m=approvals]'))$('psub').textContent=n+' waiting on you';NET.waiting(n)}
function resolve(row,ok){var who=row.querySelector('b').textContent,t=row.querySelector('.t').textContent;row.remove();var r=$('rs-'+who);if(r){r.textContent='WORKING';r.classList.remove('n')}act(who,(ok?'Approved: ':'Denied: ')+t);reply((ok?'Approved: ':'Denied: ')+t+'. (Demo: nothing ran.)');counts()}
document.querySelectorAll('#apl .ap').forEach(function(r){r.querySelector('.ok').addEventListener('click',function(){resolve(r,true)});r.querySelector('.dn').addEventListener('click',function(){resolve(r,false)})});
document.querySelectorAll('.sw').forEach(function(s){s.setAttribute('aria-checked',s.classList.contains('on'));s.addEventListener('click',function(){var o=s.classList.toggle('on');s.setAttribute('aria-checked',o);var n=s.firstChild.textContent;act('JARVIS',n.charAt(0)+n.slice(1).toLowerCase()+(o?' on.':' off.'));if(s.id==='sw-auto'&&o){document.querySelectorAll('#apl .ap').forEach(function(r){var lvl=r.querySelector('.s i');if(!lvl.classList.contains('h'))resolve(r,true)});reply('Auto-approve is on for low and medium items. High-risk items still wait for you. (Demo)')}})});
$('estop').addEventListener('click',function(){stopped=!stopped;document.body.classList.toggle('paused',stopped);this.classList.toggle('off',stopped);this.textContent=stopped?'Resume everything':'Emergency stop';$('sysst').textContent=stopped?'Halted':'Online';NET.halt(stopped);pill();act('JARVIS',stopped?'All modules halted.':'All modules resumed.',stopped);reply(stopped?'All modules halted. (Demo)':'All modules resumed. (Demo)')});
$('tctl').addEventListener('click',function(){reply('Manual control is yours. I\'ll wait for your commands. (Demo)');act('JARVIS','Manual control handed to you.')});
setS('STANDBY');counts();
// ---- PANELS -----------------------------------------------------------------
// Click a region's label and the network flies to it while its panel opens. Conversation and
// Control have no region. Escape, the cross, or a click on empty space closes the panel again.
(function(){
 var panel=$('panel'),cur=null,from=null,OWN={talk:['CONVERSATION','everything said so far'],control:['CONTROL','switches \u00b7 voice \u00b7 stop']};
 function fit(){panel.style.bottom=window.innerWidth<900?window.innerHeight-document.querySelector('.talk').getBoundingClientRect().top+10+'px':''}  // phones: it sits on the talk bar
 function show(id,by){
  if(id===cur)return hide();
  var n=document.querySelector('.node[data-open="'+id+'"]');cur=id;from=by;
  panel.style.setProperty('--c',n?getComputedStyle(n).getPropertyValue('--c').trim():'#a9d2ff');
  $('ptitle').textContent=n?label(id):OWN[id][0];$('psub').textContent=n?n.querySelector('span').textContent:OWN[id][1];
  document.querySelectorAll('.mod').forEach(function(m){m.classList.toggle('on',m.dataset.m===id)});
  document.querySelectorAll('[data-open]').forEach(function(b){b.setAttribute('aria-expanded',b.dataset.open===id)});
  panel.hidden=false;document.body.classList.add('paneled');fit();$('pbody').scrollTop=id==='talk'?1e6:0;NET.focus(n?id:null);$('ptitle').focus({preventScroll:true})}
 function hide(){if(!cur)return;cur=null;panel.hidden=true;document.body.classList.remove('paneled');NET.focus(null);
  document.querySelectorAll('[data-open]').forEach(function(b){b.setAttribute('aria-expanded',false)});if(from){if(from.classList.contains('node'))from.style.visibility='visible';from.focus({preventScroll:true})}}   // an open region's label is hidden, and hidden things can't take the focus
 document.querySelectorAll('[data-open]').forEach(function(b){b.setAttribute('aria-expanded',false);b.addEventListener('click',function(e){e.stopPropagation();show(b.dataset.open,b)})});
 $('caption').addEventListener('click',function(){if(!String(window.getSelection()))show('talk',$('history'))});
 $('pclose').addEventListener('click',hide);NET.onempty=hide;
 document.addEventListener('keydown',function(e){if(e.key==='Escape')hide()});
 window.addEventListener('resize',fit);if(window.ResizeObserver)new ResizeObserver(fit).observe(document.querySelector('.talk'));
})();
// ---- HOLOGRAPHIC MODE + BOOT SCREEN ------------------------------------------
// Holographic mode adds fine scanlines and a little colour fringing to the labels. The boot
// screen runs a short startup sequence built from the real state of the page, and each step
// grows its region out of the core. Both can be switched off in Control.
(function(){
 function store(k,v){try{localStorage.setItem(k,v)}catch(e){}}
 function set(s,on){s.classList.toggle('on',on);s.setAttribute('aria-checked',on)}
 var holo=$('sw-holo'),boot=$('sw-boot');
 set(holo,document.body.classList.contains('holo'));
 var bootOn=true;try{bootOn=localStorage.getItem('jarvis-boot')!=='off'}catch(e){}set(boot,bootOn);
 holo.addEventListener('click',function(){var on=holo.classList.contains('on');document.body.classList.toggle('holo',on);store('jarvis-holo',on?'on':'off')});
 boot.addEventListener('click',function(){store('jarvis-boot',boot.classList.contains('on')?'on':'off')});

 var B=$('boot');if(!B||B.hidden)return;
 var log=$('blog'),bar=$('bbar'),pct=$('bpct'),done=$('bdone'),finished=false,timers=[];
 var news=window.NEWS_SNAPSHOT&&window.NEWS_SNAPSHOT.countries?Object.keys(window.NEWS_SNAPSHOT.countries).length:0;
 var zone='UTC';try{zone=Intl.DateTimeFormat().resolvedOptions().timeZone}catch(e){}
 var mods=document.querySelectorAll('.ros').length,pend=document.querySelectorAll('#apl .ap').length;
 // text, result, regions that grow, and 1 for a warning
 var steps=[['Initializing core systems','OK',[]],['Loading '+mods+' modules','OK',['memory']],['Linking Discord and Telegram','OK',['inbox']],['Calibrating voice and speech','READY',['music']],['Syncing clock: '+zone.replace(/_/g,' '),'OK',['calendar']],['Opening world news feed: '+news+' countries','OK',['world']],['Checking home and lab sensors','OK',['home','systems']],['Approvals waiting',pend+' PENDING',['approvals'],1]];
 NET.open(null,false);NET.ignite(.08,true);NET.waiting(0);
 function line(t,r,w){var d=document.createElement('div');d.textContent='> '+t+' ';var sp=document.createElement('span');if(w)sp.className='w';sp.textContent='['+r+']';d.appendChild(sp);log.appendChild(d);log.scrollTop=log.scrollHeight}
 function finish(){if(finished)return;finished=true;timers.forEach(clearTimeout);bar.style.width='100%';pct.textContent='100%';NET.ignite(1);NET.open(null,true);counts();
  var h=new Date().getHours();try{h=+new Intl.DateTimeFormat('en-US',{hour:'2-digit',hourCycle:'h23',timeZone:zone}).format(new Date())%24}catch(e){}
  done.textContent='All systems online. Good '+(h<12?'morning':h<18?'afternoon':'evening')+', sir.';
  setTimeout(function(){B.classList.add('out');document.documentElement.classList.remove('booting');setTimeout(function(){B.hidden=true},700);if(window.jvAct)jvAct('JARVIS','Boot sequence complete.')},900)}
 steps.forEach(function(s,i){timers.push(setTimeout(function(){line(s[0],s[1],s[3]);s[2].forEach(function(r){NET.open(r,true)});var v=Math.round((i+1)/steps.length*100);NET.ignite(.08+.92*v/100);bar.style.width=v+'%';pct.textContent=v+'%';if(i===steps.length-1)finish()},300+i*330))});
 B.addEventListener('click',finish);document.addEventListener('keydown',function k(){finish();document.removeEventListener('keydown',k)});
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
  var t=d.updated||'';$('nmeta').textContent=keys.length+' countries, local outlets, updated '+t.replace('T',' ');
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
