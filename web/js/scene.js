/* The network behind everything: a glowing brain whose neurons keep firing, and one tangle of nodes for each thing Jarvis can do.
 * Plain WebGL2, no libraries and nothing loaded from the internet. js/app.js drives it through window.NET:
 *   NET.open(id,on)     a region grows out of the core (the boot screen opens them one by one)
 *   NET.focus(id)       fly to a region; null flies back out
 *   NET.use(id,secs)    light a region up, because Jarvis worked there
 *   NET.mood(state)     STANDBY, LISTENING, THINKING...: how fast the core turns and how much it sends out
 *   NET.waiting(n)      one satellite for each thing waiting for your OK
 *   NET.halt(on)        the emergency stop freezes everything
 *   NET.tint(a,b)       colours of the core, from the palette
 *   NET.form(f)         'brain' or 'man': which shape the core takes
 * window.JV_LEVEL (0..1, how loud you or Jarvis are) makes the brain swell and fire faster.
 *
 * Regions are the <button class="node" data-open="..."> labels in index.html; their --c is the region's colour.
 * To move one, edit PLACE below: its angle in degrees (0 = right, 90 = top), its distance and its depth.
 * Slow computers get a simpler picture by themselves (see QUALITY). Without WebGL2 a flat version is drawn. */
(function(){
'use strict';
if(window.NET)return;                                       // already drawn
var PLACE={memory:[98,.96,-.30],approvals:[126,.99,.36],world:[162,.98,.28],systems:[-162,1.03,-.16],calendar:[-126,1.0,.38],business:[-90,1.08,.08],inbox:[-54,1.0,.20],music:[-12,1.03,.40],health:[68,1.02,-.10],home:[36,1.0,.12],files:[-33,1.12,-.26]};
// how sharp the picture is, and whether it glows; steps down by itself when frames take too long
var QUALITY=[{dpr:1,bloom:false},{dpr:1.25,bloom:true},{dpr:2,bloom:true}];
var CAM=2.6,HALF=1.6,TAU=Math.PI*2,MAXSAT=6;   // camera distance, and half the screen's height in scene units
var cv=document.getElementById('net'),still=window.matchMedia&&matchMedia('(prefers-reduced-motion:reduce)').matches;
var dark=document.documentElement.classList.contains('booting')?0:1;   // 0: js/app.js grows it all during the boot screen
var nodes=[].slice.call(document.querySelectorAll('.node')).filter(function(b){return PLACE[b.dataset.open]});
var reg=nodes.map(function(b){var p=PLACE[b.dataset.open],a=p[0]*Math.PI/180;return{id:b.dataset.open,el:b,u:[Math.cos(a)*p[1],Math.sin(a)*p[1],p[2]],c:hex(getComputedStyle(b).getPropertyValue('--c')),open:dark,want:dark,light:1,act:0,until:0,hover:false,seen:1,spin:0,dir:p[0]%2?1:-1,w:0,h:0,dx:0,dy:0,C:[0,0,0]}});
var NR=Math.max(1,reg.length);                            // how many regions the shaders hold
function hex(v){v=(v||'').trim();if(v[0]!=='#'){v=v.match(/[\d.]+(?=[ )])/g);return v&&v.length>2?v.slice(-3).map(Number):[1,1,1]}if(v.length===4)v='#'+v[1]+v[1]+v[2]+v[2]+v[3]+v[3];var n=parseInt(v.slice(1),16);return[(n>>16&255)/255,(n>>8&255)/255,(n&255)/255]}
function find(id){for(var i=0;i<reg.length;i++)if(reg[i].id===id)return reg[i];return null}

/* ---- SHAPE ---- always the same tangle, so you learn where things are */
var seed=11;function rnd(){seed=seed+0x6D2B79F5|0;var t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}
function unit(){var u=rnd()*2-1,a=rnd()*TAU,s=Math.sqrt(1-u*u);return[s*Math.cos(a),u,s*Math.sin(a)]}
var wires=[],dots=[],tethers=[],pulses=[],rays=[],orbit=[],stars=[];
reg.forEach(function(r,k){
 var all=[];function node(x,y,z){var n=[x,y,z,rnd()*10];all.push(n);dots.push(n.concat(k,.55+Math.pow(rnd(),5)*2.2));return n}
 function wire(a,b){wires.push(a.concat(b,k,.45+rnd()*.75))}
 for(var s=0;s<17;s++){                                    // strands: short random walks that stay near the middle
  var far=s>14,m=far?1.05+rnd()*.4:Math.cbrt(rnd())*.74,d=unit(),n=node(d[0]*m,d[1]*m*.8,d[2]*m),first=n,steps=far?2+rnd()*3:5+rnd()*9;
  for(var j=0;j<steps;j++){var v=unit(),L=.14+rnd()*.26,pull=far?.2:Math.hypot(n[0],n[1],n[2])*1.1,q=node(n[0]+(v[0]-n[0]*pull)*L,n[1]+(v[1]-n[1]*pull*1.2)*L,n[2]+(v[2]-n[2]*pull)*L);wire(n,q);n=q}
  if(far||rnd()<.25)wire(n,first)}
 for(var i=0;i<30;i++){var e=all[Math.floor(rnd()*all.length)],c=unit(),bend=.10+rnd()*.32,ctrl=[c[0]*bend,c[1]*bend,c[2]*bend];
  for(var t=0;t<9;t++)tethers.push(e.concat(k,ctrl,t/9,(t+1)/9));
  pulses.push(e.concat(k,ctrl,rnd(),.05+rnd()*.10));pulses.push(e.concat(k,ctrl,rnd(),.05+rnd()*.10))}
});
for(var i=0;i<150;i++){var d=unit();rays.push([d[0],d[1],d[2]*.55-.12,i%5?.35+rnd()*1.1:2+rnd()*3,rnd(),.25+rnd()*.75]);
 var ray=rays[i],best=-9;reg.forEach(function(r,k){var u=r.u,c=(u[0]*ray[0]+u[1]*ray[1]+u[2]*ray[2]*.4)/Math.hypot(u[0],u[1],u[2]*.4);if(c>best){best=c;ray[6]=k}})}   // the region it points at: its light turns into that colour
[[1.22,.62,.12,150],[1.42,-.42,.46,170],[1.62,.30,-.34,170],[1.95,-.70,.10,170]].forEach(function(o,k){  // radius, tilts, dots
 var cx=Math.cos(o[1]),sx=Math.sin(o[1]),cz=Math.cos(o[2]),sz=Math.sin(o[2]);
 for(var i=0;i<o[3];i++){var a=i/o[3]*TAU+(rnd()-.5)*.02,row=(rnd()<.3?.035:0),b=Math.pow(rnd(),2.2);
  orbit.push([a,o[0]+row,.45+b*1.1,.011+b*.017,cz,sz,k===1?1:0,-sz*sx,cz*sx,cx])}});
for(i=0;i<620;i++){var g=unit(),b=Math.pow(rnd(),6);stars.push([g[0]*7,g[1]*7,g[2]*7,rnd()*TAU,.35+b*.65,1.1+b*2.6])}

/* ---- BRAIN ---- the core is a human brain drawn in light: two halves whose folds wind like a real cortex over a dark,
 * closed body you can't see through, a finely ridged cerebellum and the stem, with neurons on it that fire on their own and set off their
 * neighbours, so sparks are always running along the links. Sizes are in brain units: half its length is 1; x points to the front */
var BRAIN_TURN=rows(mul(about(.14,0,0),about(0,Math.PI-.30,0)));   // how it stands: from the side with the front to the left, a little from above, so both halves show
var WAVES=[],SKIN=[],glitter=[];   // the waves that make its folds; where each part of its skin starts; the glowing dust that covers it
var MID=.075,SIDE=.70;   // each half's middle sits this close to the centre line, so the inner faces almost touch with only a thin groove between; SIDE: how far each reaches out
/* Its colour is the Core colour from the palette, until Jarvis's state calls for another: NET.feel(name,secs) or the mood below */
var FEEL={danger:[1,.10,.14],good:[.16,1,.42],warn:[1,.60,.06],think:[.66,.36,1],listen:[.62,.95,1]},feeling={name:null,until:0},brainCol=[.24,.55,1],feelAmt=0,feelCol=[1,1,1];
var folds=[],shell=[],neurons=[],links=[],sparks=[],MAXSPARK=420;
(function(){
 function stand(p){var r=BRAIN_TURN;return[r[0]*p[0]+r[1]*p[1]+r[2]*p[2],r[3]*p[0]+r[4]*p[1]+r[5]*p[2],r[6]*p[0]+r[7]*p[1]+r[8]*p[2]]}
 function bell(x,c,w){return Math.exp(-(x-c)*(x-c)/(w*w))}
 function ramp(x,a,b){var t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t)}
 // a point on one half, from a direction: x to the front, y up, z out to that side (h is the side)
 function cortex(d,h){var out=d[2]*h,px=d[0],py,pz;
  if(d[1]>0)py=d[1]*(.66-.10*px*px);                        // the dome: highest over the middle
  else{py=d[1]*.44;var u=-d[1];
   py+=u*(.30*ramp(px,.38,.72)                               // the frontal lobe sits higher underneath
     -.16*bell(px,-.02,.36)                                  // the temporal lobe hangs low
     +.26*ramp(-px,.42,.80))}                                // and the back is raised over the cerebellum
  pz=out>0?d[2]*SIDE*(1-.18*Math.max(px,0)*Math.max(px,0)):d[2]*.06;   // narrower at the front, flat where the halves face each other
  return[px*.98,py+.10,pz+h*MID]}
 // which way the surface faces there, so the far side can fade and the outline glow: the halves, the cerebellum and the stem are roughly egg shapes
 function facing(p){var c,r;if(p[1]<-.30&&p[0]<-.18&&Math.abs(p[2])<.14&&p[1]<-.5){c=[p[0],p[1],0];r=[.1,9,.1]}             // the stem: straight out from its middle
  else if(p[0]<-.3&&p[1]<-.2&&p[1]-.10<-.44*Math.sqrt(Math.max(0,1-p[0]*p[0]))+.05){c=[-.62,-.40,0];r=[.30,.19,.58]}
  else{var h=p[2]<0?-1:1;c=[0,.10,h*MID];r=[.98,p[1]>.1?.6:.44,SIDE]}
  var n=[(p[0]-c[0])/(r[0]*r[0]),(p[1]-c[1])/(r[1]*r[1]),(p[2]-c[2])/(r[2]*r[2])],l=Math.hypot(n[0],n[1],n[2])||1;return stand([n[0]/l,n[1]/l,n[2]/l])}
 function seg(a,b,w){var m=[(a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2];folds.push(stand(a).concat(stand(b),w,facing(m)))}
 function neuron(p){var q=stand(p);neurons.push({p:q,n:facing(p),v:0,f:0,rest:0,next:[]});return q}
 // the folds: where a field of crossing waves passes zero. Waves of one length in every direction give the winding, branching
 // grooves of a real cortex, about a tenth of the brain's length apart
 for(var i=0;i<14;i++){var k=unit();WAVES.push([k[0]*40,k[1]*40,k[2]*40,rnd()*TAU])}
 function field(p){var s=0;for(var i=0;i<WAVES.length;i++){var w=WAVES[i];s+=Math.cos(w[0]*p[0]+w[1]*p[1]+w[2]*p[2]+w[3])}return s}
 var NL=320,NA=160,cand=[];
 [-1,1].forEach(function(h){
  var P=[],V=[],O=[];
  for(var a=0;a<=NA;a++)for(var l=0;l<=NL;l++){var la=-Math.PI/2+a/NA*Math.PI,lo=l/NL*TAU,d=[Math.cos(la)*Math.cos(lo),Math.sin(la),Math.cos(la)*Math.sin(lo)],p=cortex(d,h);
   P.push(p);V.push(field(p));O.push(d[2]*h)}
  function at(a,l){return a*(NL+1)+l}
  function mid(i,j){var t=V[i]/(V[i]-V[j]);return[P[i][0]+(P[j][0]-P[i][0])*t,P[i][1]+(P[j][1]-P[i][1])*t,P[i][2]+(P[j][2]-P[i][2])*t,O[i]+(O[j]-O[i])*t]}
  for(a=0;a<NA;a++)for(l=0;l<NL;l++){                         // marching squares: the zero line through each little square
   var c=[at(a,l),at(a,l+1),at(a+1,l+1),at(a+1,l)],e=[];
   for(var s=0;s<4;s++){var i0=c[s],i1=c[(s+1)%4];if((V[i0]>0)!==(V[i1]>0))e.push(mid(i0,i1))}
   for(s=0;s+1<e.length;s+=2){var A=e[s],B=e[s+1],m=[(A[0]+B[0])/2,(A[1]+B[1])/2],o=(A[3]+B[3])/2;
    if(o<-.2&&rnd()<.8)continue;                              // few on the inner face: you hardly see it
    var w=(o<-.2?.4:.75+rnd()*.25);seg(A,B,w);cand.push(B)}}
 });
 // the body: a closed skin under the folds, drawn dark, so the brain is whole and nothing behind it shows through
 // each corner: where it is, where it is on the brain before standing it up (the folds are worked out from that), which way it faces, and which part
 function skin(f,NU,NV,kind,mid){var G=[],start=shell.length;for(var a=0;a<=NV;a++)for(var l=0;l<=NU;l++){var la=-Math.PI/2+a/NV*Math.PI,lo=l/NU*TAU,q=f([Math.cos(la)*Math.cos(lo),Math.sin(la),Math.cos(la)*Math.sin(lo)]);G.push(stand(q).concat(q,facing(q),kind))}
  for(a=0;a<NV;a++)for(l=0;l<NU;l++){var i=a*(NU+1)+l,j=i+NU+1;[G[i],G[i+1],G[j],G[i+1],G[j+1],G[j]].forEach(function(q){shell.push(q)})}
  SKIN.push({from:start,count:shell.length-start,mid:stand(mid)})}
 skin(function(d){return[-.62+d[0]*.29,-.40+d[1]*.18,d[2]*.56]},48,24,1,[-.62,-.40,0]);
 [-1,1].forEach(function(h){skin(function(d){var p=cortex(d,h),c=[0,.10,h*MID];return[c[0]+(p[0]-c[0])*.99,c[1]+(p[1]-c[1])*.99,c[2]+(p[2]-c[2])*.99]},96,48,0,[0,.1,h*.35])});
 // the dust: tens of thousands of small lights over the surface, in winding bands along both sides of each groove, so they trace the folds
 function dust(q,size){glitter.push(stand(q).concat(facing(q),rnd(),size))}
 for(var tries=0;glitter.length<42000&&tries<400000;tries++){var h=rnd()<.5?-1:1,d=unit(),o=d[2]*h;if(o<-.2&&rnd()<.85)continue;
  var q=cortex(d,h),f=Math.abs(field(q));var r=Math.exp(-(f-.85)*(f-.85)/.18);if(rnd()>.04+.96*r*r)continue;var c=[0,.10,h*MID];dust([c[0]+(q[0]-c[0])*1.005,c[1]+(q[1]-c[1])*1.005,c[2]+(q[2]-c[2])*1.005],Math.pow(rnd(),3))}
 for(i=0;i<3800;i++){var d=unit(),y=d[1];if(rnd()>.25+.75*Math.pow(Math.abs(Math.cos(y*95*.18*Math.PI)),2))continue;dust([-.62+d[0]*.295,-.40+d[1]*.183,d[2]*.565],Math.pow(rnd(),3)*.7)}
 for(i=0;i<900;i++){var a=rnd()*TAU,t=rnd();dust([-.24-.12*t+Math.cos(a)*(.10-.03*t),-.24-.74*t,Math.sin(a)*(.11-.03*t)],Math.pow(rnd(),3)*.6)}
 for(i=0;i<cand.length;i++)if(rnd()<560/cand.length)neuron(cand[i]);
 // the cerebellum: a smaller ball tucked under the back, with fine ridges running across it
 for(var r=0;r<17;r++){var y=-.92+r*.115,ring=Math.sqrt(1-y*y),prev=null;
  for(i=0;i<=56;i++){var a=i/56*TAU,wob=1+.03*Math.sin(a*9+r),p=[-.62+Math.cos(a)*.30*ring*wob,-.40+y*.19,Math.sin(a)*.58*ring*wob];if(prev)seg(prev,p,.5);if(i%8===3)neuron(p);prev=p}}
 // the stem, going down from the middle
 for(i=0;i<6;i++){var a=i/6*TAU,top=[-.24+Math.cos(a)*.10,-.24,Math.sin(a)*.11],bot=[-.36+Math.cos(a)*.07,-.98,Math.sin(a)*.08];seg(top,bot,.5);neuron([(top[0]+bot[0])/2,-.62,(top[2]+bot[2])/2])}
 // links: each neuron reaches its nearest few, and a few long ones cross the brain
 function dist(a,b){return Math.hypot(a.p[0]-b.p[0],a.p[1]-b.p[1],a.p[2]-b.p[2])}
 var seen={};function link(i,j){var key=i<j?i+'-'+j:j+'-'+i;if(seen[key]||i===j)return;seen[key]=1;var L=dist(neurons[i],neurons[j]);links.push({a:i,b:j,L:L});neurons[i].next.push(j);neurons[j].next.push(i)}
 neurons.forEach(function(n,i){var near=neurons.map(function(m,j){return[dist(n,m),j]}).sort(function(a,b){return a[0]-b[0]});
  for(var k=1;k<=3;k++)if(near[k][0]<.42)link(i,near[k][1]);if(rnd()<.06)link(i,near[8+Math.floor(rnd()*20)][1])});
})();

/* ---- MAN ---- the other form Jarvis can take: a man seen from the chest up, faceless, drawn in flowing lines of light over a dark body,
 * like a figure made of glowing threads. Built once from a smooth shape (a distance field), so the lines can run over it anywhere.
 * Same units as the brain; y up, the face looks at you (+z). Neurons fire over him the same way */
var MAN={folds:[],glitter:[],shell:[],neurons:[],links:[],lines:[],built:false};
function buildMan(){if(MAN.built)return;MAN.built=true;seed=29;   // only worked out the first time he is chosen
 var S=1.2;                                                  // the whole figure, scaled to sit where the brain does
 function cl(v,a,b){return v<a?a:v>b?b:v}
 function sm(a,b,k){var h=Math.max(k-Math.abs(a-b),0)/k;return Math.min(a,b)-h*h*k*.25}
 function ell(x,y,z,c,r){var a=(x-c[0])/r[0],b=(y-c[1])/r[1],d=(z-c[2])/r[2],k0=Math.sqrt(a*a+b*b+d*d),k1=Math.sqrt(a*a/(r[0]*r[0])+b*b/(r[1]*r[1])+d*d/(r[2]*r[2]));return k0*(k0-1)/(k1||1e-6)}
 function cap(x,y,z,a,b,ra,rb){var bx=b[0]-a[0],by=b[1]-a[1],bz=b[2]-a[2],px=x-a[0],py=y-a[1],pz=z-a[2],h=cl((px*bx+py*by+pz*bz)/(bx*bx+by*by+bz*bz),0,1);return Math.hypot(px-bx*h,py-by*h,pz-bz*h)-(ra+(rb-ra)*h)}
 // the shape: a man's head with a square jaw and short hair, a strong neck, broad shoulders and chest, and the tops of his arms
 function sdf(x,y,z){var ax=Math.abs(x),d;
  d=sm(ell(x,y,z,[0,.70,0],[.148,.20,.178]),ell(x,y,z,[0,.745,-.035],[.152,.17,.168]),.06);   // face and skull
  d=sm(d,ell(x,y,z,[0,.565,.03],[.122,.10,.135]),.07);                                        // jaw
  d=sm(d,ell(x,y,z,[0,.49,.085],[.068,.042,.058]),.05);                                       // chin
  d=sm(d,ell(x,y,z,[0,.655,.175],[.022,.06,.03]),.025);                                       // the line of the nose
  d=sm(d,ell(ax,y,z,[.148,.655,-.005],[.026,.052,.034]),.02);                                 // ears
  d=sm(d,cap(x,y,z,[0,.57,-.035],[0,.30,-.005],.088,.102),.05);                               // neck
  d=sm(d,cap(ax,y,z,[.04,.42,-.05],[.32,.245,-.035],.055,.068),.09);                           // the slope from neck to shoulder
  d=sm(d,ell(x,y,z,[0,-.01,.005],[.43,.25,.215]),.12);                                         // chest
  d=sm(d,ell(x,y,z,[0,-.30,-.005],[.405,.66,.215]),.14);                                      // body
  d=sm(d,ell(ax,y,z,[.165,.035,.095],[.165,.118,.10]),.07);                                   // pecs
  d=sm(d,ell(ax,y,z,[.455,.135,-.005],[.14,.14,.13]),.08);                                    // shoulders
  d=sm(d,cap(ax,y,z,[.48,.10,-.01],[.55,-.70,-.045],.108,.088),.05);                         // arms
  return Math.max(d,-1.06-y)}
 function grad(x,y,z){var e=.002,g=[sdf(x+e,y,z)-sdf(x-e,y,z),sdf(x,y+e,z)-sdf(x,y-e,z),sdf(x,y,z+e)-sdf(x,y,z-e)],l=Math.hypot(g[0],g[1],g[2])||1;return[g[0]/l,g[1]/l,g[2]/l]}
 // the flowing lines are where these fields pass whole numbers: each part of him has its own, so they follow his shape
 function part(x,y,z){var ax=Math.abs(x);if(y>.50)return'head';if(ax>.43&&y<.10)return'arm';if(y>.27&&ax<.15)return'neck';return'body'}
 var FAM={
  head:[function(x,y,z){var hair=y>.79-.23*(1-cl(z/.14,0,1));return hair?Math.atan2(x,y-.42)*17:NaN},
        function(x,y,z){var r=Math.hypot(x/.118,(y-.625)/.165);return z>-.02&&r>.62&&r<1.32?r*5.2:NaN}],
  neck:[function(x,y,z){return x/(.1+(.5-y)*.25)*3.4}],
  body:[function(x,y,z){var ax=Math.abs(x);return z>.04?(y-1.7*Math.pow(ax,1.12)+.16*Math.exp(-(ax-.17)*(ax-.17)/.014-(y-.02)*(y-.02)/.010))*17:NaN},   // over the chest: a V down to the breastbone, swept round the pecs
        function(x,y,z){var ax=Math.abs(x);return z<.10?Math.atan2(x,z+.12)*(1.25-.25*y)*6:NaN}],                                                       // round the sides and back: running down
  arm:[function(x,y,z){var ax=Math.abs(x),cx=.49+(.13-y)/.83*.065;return Math.atan2(z+.02,ax-cx)*2.2}]};
 var WID={head:[3.6,4],neck:[3.4],body:[4.6,3],arm:[3]};
 function bright(L){var h=Math.sin(L*127.1+311.7)*43758.5453;h-=Math.floor(h);return .25+.75*h*h}   // some threads shine, most are faint
 function near1(v){if(v!==v)return 0;var f=Math.abs(v-Math.round(v))*2;return Math.pow(1-f,6)}
 // the body: marching tetrahedra through the field, each triangle turned to face outwards
 var X0=-.74,Y0=-1.1,Z0=-.36,D=.028,NX=54,NY=76,NZ=27,V=new Float32Array((NX+1)*(NY+1)*(NZ+1)),tris=[];
 function vi(i,j,k){return(k*(NY+1)+j)*(NX+1)+i}
 function gg(i,j,k){function at(a,b,c){return V[vi(cl(a,0,NX),cl(b,0,NY),cl(c,0,NZ))]}return[at(i+1,j,k)-at(i-1,j,k),at(i,j+1,k)-at(i,j-1,k),at(i,j,k+1)-at(i,j,k-1)]}   // which way is out, from the grid
 for(var k=0;k<=NZ;k++)for(var j=0;j<=NY;j++)for(var i=0;i<=NX;i++)V[vi(i,j,k)]=sdf(X0+i*D,Y0+j*D,Z0+k*D);
 var CO=[[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]],TET=[[0,5,1,6],[0,1,2,6],[0,2,3,6],[0,3,7,6],[0,7,4,6],[0,4,5,6]];
 for(k=0;k<NZ;k++)for(j=0;j<NY;j++)for(i=0;i<NX;i++){
  var cv=CO.map(function(o){return V[vi(i+o[0],j+o[1],k+o[2])]}),neg=0;for(var c=0;c<8;c++)if(cv[c]<0)neg++;if(!neg||neg===8)continue;
  var cp=CO.map(function(o){var a=i+o[0],b=j+o[1],c=k+o[2];return[X0+a*D,Y0+b*D,Z0+c*D,gg(a,b,c)]});
  TET.forEach(function(t){var inn=[],out=[];t.forEach(function(c){(cv[c]<0?inn:out).push(c)});if(!inn.length||!out.length)return;
   function cut(a,b){var s=cv[a]/(cv[a]-cv[b]),p=cp[a],q=cp[b];var n=[0,1,2].map(function(i){return p[3][i]+(q[3][i]-p[3][i])*s}),l=Math.hypot(n[0],n[1],n[2])||1;return[p[0]+(q[0]-p[0])*s,p[1]+(q[1]-p[1])*s,p[2]+(q[2]-p[2])*s,n[0]/l,n[1]/l,n[2]/l]}
   if(inn.length===1)tris.push([cut(inn[0],out[0]),cut(inn[0],out[1]),cut(inn[0],out[2])]);
   else if(inn.length===3)tris.push([cut(out[0],inn[0]),cut(out[0],inn[1]),cut(out[0],inn[2])]);
   else{var a=cut(inn[0],out[0]),b=cut(inn[0],out[1]),e=cut(inn[1],out[1]),f=cut(inn[1],out[0]);tris.push([a,b,e]);tris.push([a,e,f])}})}
 var area=[],total=0;
 tris.forEach(function(t){var a=t[0],b=t[1],c=t[2],u=[b[0]-a[0],b[1]-a[1],b[2]-a[2]],v=[c[0]-a[0],c[1]-a[1],c[2]-a[2]],n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],
   m=[(a[0]+b[0]+c[0])/3,(a[1]+b[1]+c[1])/3,(a[2]+b[2]+c[2])/3],g=[a[3]+b[3]+c[3],a[4]+b[4]+c[4],a[5]+b[5]+c[5]],A=Math.hypot(n[0],n[1],n[2])/2;
  if(n[0]*g[0]+n[1]*g[1]+n[2]*g[2]<0){t[1]=c;t[2]=b}
  total+=A;area.push(total);
  t.forEach(function(p){MAN.shell.push([p[0]*S,p[1]*S,p[2]*S,p[3],p[4],p[5]])});
  // the lines through this triangle
  var pa=part(m[0],m[1],m[2]);FAM[pa].forEach(function(F,fi){var val=t.map(function(p){return F(p[0],p[1],p[2])});if(val.some(function(v){return v!==v}))return;
   var lo=Math.ceil(Math.min(val[0],val[1],val[2])),hi=Math.floor(Math.max(val[0],val[1],val[2]));
   for(var L=lo;L<=hi;L++){var pts=[];for(var e=0;e<3;e++){var p=t[e],q=t[(e+1)%3],va=val[e],vb=val[(e+1)%3];if((va<L)!==(vb<L)){var s=(L-va)/(vb-va);pts.push([(p[0]+(q[0]-p[0])*s)*S,(p[1]+(q[1]-p[1])*s)*S,(p[2]+(q[2]-p[2])*s)*S])}}
    if(pts.length===2)MAN.folds.push(pts[0].concat(pts[1],WID[pa][fi]*bright(L+fi*31)*1.6,[g[0]/3,g[1]/3,g[2]/3]))}})});
 // the dust: thickest along the lines
 function pick(){var r=rnd()*total,lo=0,hi=area.length-1;while(lo<hi){var mid=lo+hi>>1;if(area[mid]<r)lo=mid+1;else hi=mid}var t=tris[lo],a=rnd(),b=rnd();if(a+b>1){a=1-a;b=1-b}
  return[0,1,2].map(function(i){return t[0][i]+(t[1][i]-t[0][i])*a+(t[2][i]-t[0][i])*b})}
 for(var tries=0;MAN.glitter.length<22000&&tries<300000;tries++){var p=pick(),pa=part(p[0],p[1],p[2]),best=0;
  FAM[pa].forEach(function(F){best=Math.max(best,near1(F(p[0],p[1],p[2])))});if(rnd()>.03+.97*best*best)continue;
  var g=grad(p[0],p[1],p[2]);MAN.glitter.push([(p[0]+g[0]*.004)*S,(p[1]+g[1]*.004)*S,(p[2]+g[2]*.004)*S].concat(g,rnd(),Math.pow(rnd(),3)))}
 // neurons scattered over him, each reaching its nearest few
 for(i=0;i<460;i++){p=pick();if(p[1]<-.85){i--;continue}MAN.neurons.push({p:[p[0]*S,p[1]*S,p[2]*S],n:grad(p[0],p[1],p[2]),v:0,f:0,rest:0,next:[]})}
 var N=MAN.neurons,seen={};function d2(a,b){return Math.hypot(a.p[0]-b.p[0],a.p[1]-b.p[1],a.p[2]-b.p[2])}
 N.forEach(function(n,i){var near=N.map(function(m,j){return[d2(n,m),j]}).sort(function(a,b){return a[0]-b[0]});
  for(var k=1;k<=3;k++){var j=near[k][1],key=i<j?i+'-'+j:j+'-'+i;if(near[k][0]<.3&&!seen[key]){seen[key]=1;MAN.links.push({a:i,b:j});MAN.lines.push(n.p.concat(N[j].p,1));n.next.push(j);N[j].next.push(i)}}});
}

/* Which one Jarvis is: 'brain' or 'man', from NET.form. Both take the palette colour and change colour with his mood */
var FORM='brain',BRAIN={neurons:neurons};

/* ---- STATE ---- */
var W=0,H=0,ppu=1,cur=null,goal=null,focus=null,free={x:0,y:0},time=0,last=0,yaw=0,pitch=0,rot=[1,0,0,0,1,0,0,0,1],ptr=[0,0],userZoom=1,held=null;
var busy=0,mood=0,listen=0,level=0,halted=false,halt=0,ignite=dark||.08,igniteTo=ignite,glare=1,tintA=[1,.48,.12],tintB=[1,.82,.54],tintE=[1,.12,.31],trail=[.30,1,.37],sats=[],frames=0,sum=0,q=2,dirty=true;
var topbar=document.querySelector('.top'),talk=document.querySelector('.talk'),panel=document.getElementById('panel');

/* ---- TURNING ---- how you have turned it, kept as a quaternion: any way you like, as far as you like, with no awkward angles */
var pinned=false;   // hand control is on: the network holds still (no sway, no turning by drag), see js/hands.js
var FRONT=[0,0,0,1],you=FRONT,sky=FRONT,spin=[0,0],aim=null,back=null;   // spin: still turning after you let go. aim: where it glides by itself. back: how you had it before a region opened
function mul(a,b){return[a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]]}
function whole(q){var l=Math.hypot(q[0],q[1],q[2],q[3]);return q.map(function(v){return v/l})}
function about(x,y,z){var a=Math.hypot(x,y,z),s=a?Math.sin(a/2)/a:0;return[x*s,y*s,z*s,Math.cos(a/2)]}                    // radians around the screen's level, upright and forward axis
function same(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]+a[3]*b[3]}                                                      // 1 or -1: the same way round
function glide(a,b,f){var k=same(a,b)<0?-1:1;return whole(a.map(function(v,i){return v*k*(1-f)+b[i]*f}))}
function rows(q){var x=q[0],y=q[1],z=q[2],w=q[3];return[1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y), 2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x), 2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)]}
function columns(r){return new Float32Array([r[0],r[3],r[6],r[1],r[4],r[7],r[2],r[5],r[8]])}
function turnIt(x,y,z){you=whole(mul(about(x,y,z),you));sky=whole(mul(about(x*.35,y*.35,z),sky))}                      // the stars are far away: they follow slower

var area={t:0,b:0,r:0};
function layout(){                                         // where the network may go: between the top bar, the talk bar and an open panel
 W=window.innerWidth;H=window.innerHeight;ppu=H/(2*HALF);
 var t=topbar?topbar.getBoundingClientRect().bottom:0,b=talk?talk.getBoundingClientRect().top:H,r=W;
 if(panel&&!panel.hidden){var p=panel.getBoundingClientRect();if(p.width<W*.72)r=p.left;else b=Math.min(b,p.top)}
 area={t:t+4,b:b-6,r:r,full:!!panel&&!panel.hidden&&b-t<270};           // full: a panel on a phone leaves no room for labels
 reg.forEach(function(g){g.w=g.el.offsetWidth;g.h=g.el.offsetHeight});
 var h=b-t,w=focus?W:r,blob=Math.min(w*.215,(focus?H*.74:h)*.235,240),lab=reg.length?reg[0].h:0,x=Math.min((w/2-blob)*(w<700?1:.82),Math.max(h*.85,300)),y=(focus?H*.37:h/2)-blob*.76-lab*.55;
 y=Math.max(y,40);goal={X:x/ppu,Y:y/ppu,Z:Math.min(x,y*1.6)*.75/ppu,blob:blob/ppu,zoom:1,x:(r/2-W/2)/ppu,y:(H/2-(t+b)/2-lab*.25)/ppu};
 if(focus){free={x:goal.x,y:(H/2-(t+b)/2)/ppu};goal.zoom=Math.max(.9,Math.min(2.1,Math.min(r,h)*.40/blob))}   // the open region goes in the middle of what's left
 if(!cur){cur={};for(var k in goal)cur[k]=goal[k]}
 dirty=true}

function step(dt){
 if(still)reg.forEach(function(g){g.open=g.want});
 var f=still?1:1-Math.exp(-dt*4.2),k;for(k in goal)if(k!=='x'&&k!=='y')cur[k]+=(goal[k]-cur[k])*f;
 busy+=((mood?1:0)-busy)*(1-Math.exp(-dt*3));halt+=((halted?1:0)-halt)*(1-Math.exp(-dt*5));ignite+=(igniteTo-ignite)*(1-Math.exp(-dt*2.2));glare+=((focus?.42:1)-glare)*(still?1:1-Math.exp(-dt*4.2));  // the core steps back while a region is open
 level+=((window.JV_LEVEL||0)-level)*(1-Math.exp(-dt*24));
 var go=halted?0:dt*(1+busy*1.1);time+=still?0:go;
 // the way you turned it, which stays, plus a slow sway and a little of your pointer
 if(aim){you=glide(you,aim,f);if(Math.abs(same(you,aim))>.9999999){you=aim;aim=null}}
 else if(held===null&&(spin[0]||spin[1])){turnIt(spin[0]*dt,spin[1]*dt,0);spin=Math.hypot(spin[0],spin[1])<.02?[0,0]:spin.map(function(v){return v*Math.exp(-dt*2.4)})}
 var calm=pinned?0:focus?.35:1,ty=(still?0:Math.sin(time*.155)*.30+Math.sin(time*.071)*.09)*calm+ptr[0]*.16*calm,tp=(still?0:Math.sin(time*.12+1)*.10)*calm-ptr[1]*.08*calm;
 yaw+=(ty-yaw)*(1-Math.exp(-dt*6));pitch+=(tp-pitch)*(1-Math.exp(-dt*6));
 rot=rows(mul(about(pitch,yaw,0),you));
 var now=performance.now();
 reg.forEach(function(g){
  g.open+=(g.want-g.open)*(1-Math.exp(-dt*3.4));
  var on=now<g.until?1:focus===g.id?.62:g.hover?.45:busy*.28;g.act+=(on-g.act)*(1-Math.exp(-dt*(on>g.act?7:1.4)));
  var li=focus&&focus!==g.id?.30:1;g.light+=(li-g.light)*f;
  g.spin+=go*.085*g.dir*(1+g.act*2);
  g.C=spot(g.u)});
 var x=goal.x,y=goal.y,z=cur.zoom*(1+(userZoom-1)*(focus?0:1));
 if(focus){var c=find(focus).C,s=CAM/Math.max(CAM-c[2]*z,.5);x=free.x/s-c[0]*z;y=free.y/s-c[1]*z}   // in the middle, however near it is
 cur.x+=(x-cur.x)*f;cur.y+=(y-cur.y)*f;cur.z=z;
 think(dt);
 colour(dt,now);
 sats.forEach(function(s,i){s.on+=((s.gone?0:1)-s.on)*(1-Math.exp(-dt*(s.gone?2.4:3)))});sats=sats.filter(function(s){return!(s.gone&&s.on<.02)})}

function turn(p){return[rot[0]*p[0]+rot[1]*p[1]+rot[2]*p[2],rot[3]*p[0]+rot[4]*p[1]+rot[5]*p[2],rot[6]*p[0]+rot[7]*p[1]+rot[8]*p[2]]}
function brainSize(){return cur.blob*1.15*(.35+.65*ignite)*(1+level*.06+.012*Math.sin(time*1.3))}   // half its length, in scene units: it breathes, and swells a little when someone talks
function spot(u){var p=turn(u);return[p[0]*cur.X,p[1]*cur.Y,p[2]*cur.Z]}   // turned first and then stretched to the screen, so it fills it and nothing runs into the camera, whichever way it stands
function screen(p){var d=CAM-p[2]*cur.z,s=CAM/Math.max(d,.2);return[W/2+(p[0]*cur.z+cur.x)*ppu*s,H/2-(p[1]*cur.z+cur.y)*ppu*s,s]}

function place(dt){                                        // the labels: above their region, pushed apart where they'd cover each other
 var min=area.t,max=area.b,k=still?1:1-Math.exp(-dt*9);
 function fit(o){o.x=Math.max(o.w/2+8,Math.min(area.r-o.w/2-8,o.x));o.y=Math.max(min+o.h/2,Math.min(max-o.h/2,o.y))}
 var all=reg.map(function(g){var c=[g.C[0]*g.open,g.C[1]*g.open,g.C[2]*g.open],p=screen([c[0],c[1]+cur.blob*.70,c[2]]),s=Math.max(.8,Math.min(1.12,.72+.28*p[2]*p[2]));
   // with a region open, only regions still in view keep their label; they'd pile up at the edges otherwise
   var o={g:g,z:c[2],s:s,w:g.w*s,h:g.h*s,x:p[0],y:p[1],out:area.full||focus&&(focus===g.id||p[0]<0||p[0]>area.r||p[1]<min-10||p[1]>max)};fit(o);o.x0=o.x;o.y0=o.y;return o});
 var near=all.filter(function(o){return!o.out});
 // the shorter way first, then up and down, and on a small screen sideways as well, where touching is fine too
 for(var pass=0,hit=true;hit&&pass<130;pass++){hit=false;var gap=pass<40?7:1;for(var i=0;i<near.length;i++)for(var j=i+1;j<near.length;j++){
  var a=near[i],b=near[j],ox=(a.w+b.w)/2+gap-Math.abs(a.x-b.x),oy=(a.h+b.h)/2+gap-Math.abs(a.y-b.y);if(ox<=.5||oy<=.5)continue;hit=true;
  if(pass<14?oy<=ox:pass<40||a.w+b.w+23>area.r||(pass-40)%30>9){var u=(a.y0<b.y0?-1:1)*oy/2;a.y+=u;b.y-=u}else{u=(a.x0<b.x0?-1:1)*ox/2;a.x+=u;b.x-=u}fit(a);fit(b)}}
 all.sort(function(a,b){return b.z-a.z}).forEach(function(o,i){
  var g=o.g;g.dx+=(o.x-o.x0-g.dx)*k;g.dy+=(o.y-o.y0-g.dy)*k;o.x=o.x0+g.dx;o.y=o.y0+g.dy;fit(o);g.seen+=((o.out?0:focus?.92:1)-g.seen)*k;
  var al=Math.max(0,Math.min(1,(g.open-.72)/.25))*g.seen*(focus?1:.66+.34*Math.min(1,Math.max(0,(o.z+.45)/.6)));
  g.el.style.transform='translate3d('+(o.x-g.w/2).toFixed(1)+'px,'+(o.y-g.h/2).toFixed(1)+'px,0) scale('+o.s.toFixed(3)+')';
  g.el.style.opacity=al.toFixed(3);g.el.style.zIndex=20-i;g.el.style.visibility=al<.03?'hidden':'visible'})}

/* ---- FIRING ---- each neuron fires now and then by itself; a firing sends a spark down every link, and a neuron that gets enough sparks
 * in a short time fires too, so waves run across the brain. After firing a neuron rests for a moment. Busier when Jarvis is thinking or hears you */
var fired=0;
function fire(i){var n=neurons[i];n.f=1;n.v=0;n.rest=1+Math.random()*.8;fired++;
 n.next.forEach(function(j){if(sparks.length<MAXSPARK){var m=neurons[j],L=Math.hypot(n.p[0]-m.p[0],n.p[1]-m.p[1],n.p[2]-m.p[2]);sparks.push({a:i,b:j,t:0,v:(.22+Math.random()*.16)/Math.max(L,.05)})}})}
function colour(dt,now){                                   // the brain's colour: red while everything is stopped, then what Jarvis said he feels, then thinking or listening, else the palette
 var want=halted?'danger':feeling.name&&(feeling.until===0||now<feeling.until)?feeling.name:mood?'think':listen?'listen':null,amt=want?(want==='think'?.6:want==='listen'?.45:1):0;
 if(want)feelCol=FEEL[want];var k=1-Math.exp(-dt*(halted?8:3));feelAmt+=(amt-feelAmt)*k;
 for(var i=0;i<3;i++)brainCol[i]=tintA[i]+(feelCol[i]-tintA[i])*feelAmt}
function think(dt){
 if(halted)return;
 if(still){neurons.forEach(function(n){n.f=.35});sparks.length=0;return}           // reduced motion: a steady glow, no flashing
 var rate=(.035+busy*.05+level*.2+listen*.02)*ignite;
 neurons.forEach(function(n,i){n.f*=Math.exp(-dt*4.5);n.v*=Math.exp(-dt*1.6);n.rest-=dt;if(n.rest<=0&&Math.random()<rate*dt)fire(i)});
 var keen=Math.max(.5,Math.min(1.3,1.3-sparks.length/(190*(1+busy+level))*.5));   // fewer sparks running: neurons are easier to set off, so it never goes quiet and never floods
 for(var i=sparks.length-1;i>=0;i--){var s=sparks[i];s.t+=s.v*dt*(1+busy*.6);if(s.t<1)continue;sparks.splice(i,1);
  var m=neurons[s.b];if(m.rest>0)continue;m.v+=(.42+Math.random()*.6)*keen;if(m.v>=1)fire(s.b)}}

/* ---- WEBGL ---- */
var HEAD='#version 300 es\nprecision highp float;precision highp int;\n';
var COMMON=HEAD+'uniform mat3 uRot;uniform float uT,uBlob,uZoom,uPx,uIgnite,uBusy;uniform vec2 uRes,uShift;uniform vec3 uC['+NR+'],uK['+NR+'];uniform vec4 uS['+NR+'];\n'
+'const float CAM=2.6,HALF=1.6;out vec3 vC;out float vA;\n'
+'vec3 at(vec3 o,float s,int k){float a=uS[k].w,c=cos(a),n=sin(a),op=uS[k].x;o.xz=mat2(c,n,-n,c)*o.xz;vec3 w=.028*vec3(sin(uT*.8+s*6.3),cos(uT*.7+s*9.1),sin(uT*.6+s*4.7));'
+'return (uC[k]*op+uRot*((o*(1.+.05*uS[k].z)+w)*uBlob*(.15+.85*op)))*uZoom+vec3(uShift,0.);}\n'
+'vec4 eye(vec3 p){float d=CAM-p.z;return vec4(p.x*CAM/HALF*uRes.y/uRes.x,p.y*CAM/HALF,0.,d);}\n'
+'vec3 hue(vec3 c,float t){const vec3 g=vec3(.57735);float k=cos(t);return max(c*k+cross(g,c)*sin(t)+g*dot(g,c)*(1.-k),0.);}\n'   // the same light, a little further round the colour wheel
+'float side(vec3 o){return dot(o,vec3(.33,.36,.16))+.08*sin(uT*.35+o.x*2.);}\n'          // a region shimmers from one side to the other, like oil on water
+'float near(float z){return 1.-smoothstep(CAM-1.1,CAM-.3,z);}\n'                        // fades out what comes right up to the camera
+'float deep(float z){return clamp(.62+z*.55,.22,1.15)*near(z);}\n'
+'uniform vec3 uFade;float low(float y){return 1.-uFade.x*(1.-smoothstep(uFade.y,uFade.z,y));}\n'   // the man fades out below his chest, like a bust
+'uniform float uBr;vec3 brain(vec3 p){return uRot*p*uBr*uZoom+vec3(uShift,0.);}\n'          // a point of the brain, in brain units, on the screen
+'vec3 tether(vec3 n,vec3 ctrl,float t){vec3 a=vec3(uShift,0.),m=mix(a,n,.55)+uRot*ctrl*uZoom;return mix(mix(a,m,t),mix(m,n,t),t);}\n';
// a line is a thin ribbon facing you, soft at the edges, so it is the same width on every screen
var LINE='in vec2 aQ;out float vY;void line(vec3 a,vec3 b,float w){float n=CAM-.22;if(a.z>n&&b.z>n){gl_Position=vec4(3.,3.,0.,1.);vY=0.;return;}'
+'if(a.z>n)a=mix(a,b,(a.z-n)/(a.z-b.z));if(b.z>n)b=mix(b,a,(b.z-n)/(b.z-a.z));vec4 A=eye(a),B=eye(b);vec2 p=A.xy/A.w*uRes*.5,q=B.xy/B.w*uRes*.5,d=q-p;float L=max(length(d),.001);'
+'vec2 g=vec2(-d.y,d.x)/L*w*uPx;gl_Position=vec4((mix(p,q,aQ.x)+g*aQ.y)/(uRes*.5),0.,1.);vY=aQ.y;}\n';
var INK='in vec3 vC;in float vA;in float vY;out vec4 o;void main(){float e=1.-abs(vY);o=vec4(vC*vA*(e*e*.85+.15*e),0.);}';
var DOT='in vec3 vC;in float vA;out vec4 o;void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;float g=1.-d;o=vec4((vC*(g*g*.9)+vec3(1.)*pow(g,5.)*.9)*vA,0.);}';
var P={
 wires:{n:10,at:[['iA',4],['iB',4],['iM',2]],mode:'line',data:wires,fs:INK,vs:LINE+'in vec4 iA,iB;in vec2 iM;void main(){int k=int(iM.x);vec3 a=at(iA.xyz,iA.w,k),b=at(iB.xyz,iB.w,k);line(a,b,1.45+uS[k].z*.5);float z=deep(mix(a.z,b.z,.5));'
  +'vC=mix(hue(uK[k],side(mix(iA.xyz,iB.xyz,aQ.x))),vec3(1.),.03+.05*uS[k].z);vA=iM.y*z*uS[k].y*uS[k].x*(.95+.62*uS[k].z);}'},
 tethers:{n:10,at:[['iA',4],['iM',4],['iT',2]],mode:'line',data:tethers,fs:INK,vs:LINE+'in vec4 iA,iM;in vec2 iT;uniform vec3 uB;void main(){int k=int(iM.x);vec3 n=at(iA.xyz,iA.w,k);vec3 a=tether(n,iM.yzw,iT.x),b=tether(n,iM.yzw,iT.y);line(a,b,1.15);float t=mix(iT.x,iT.y,aQ.x);'
  +'vC=mix(uB,hue(uK[k],side(iA.xyz)*t),smoothstep(.02,.40,t));vA=(.17+.30*uS[k].z)*smoothstep(.22,.45,t)*deep(a.z)*uS[k].y*uS[k].x*uIgnite;}'},
 rays:{n:7,at:[['iD',4],['iH',3]],mode:'line',data:rays,fs:INK,vs:LINE+'in vec4 iD;in vec3 iH;uniform vec3 uB;void main(){vec3 c=vec3(uShift,0.),d=uRot*normalize(iD.xyz);float l=iD.w*(.35+.65*uIgnite)*mix(1.,uZoom,.5)*(1.+.10*sin(uT*.9+iH.x*40.));line(c+d*uBr*1.05*uZoom,c+d*max(l,uBr*1.4*uZoom),1.05);'
  +'vC=mix(uB,hue(uK[int(iH.z)],iH.x*.6-.3),smoothstep(.0,.40,aQ.x));vA=smoothstep(0.,.25,aQ.x)*iH.y*pow(1.-aQ.x,iD.w>1.9?1.15:1.8)*(iD.w>1.9?.12:.15)*uIgnite*(1.+uBusy*.5);}'},
 dots:{n:6,at:[['iA',4],['iM',2]],mode:'point',data:dots,fs:DOT,vs:'in vec4 iA;in vec2 iM;void main(){int k=int(iM.x);vec3 p=at(iA.xyz,iA.w,k);gl_Position=eye(p);float z=deep(p.z);gl_PointSize=max(1.5,(2.5+iM.y*2.1)*uPx*mix(1.,uZoom,.5)*CAM/max(CAM-p.z,.5));'
  +'vC=mix(hue(uK[k],side(iA.xyz)),vec3(1.),.18);vA=z*uS[k].y*uS[k].x*(.62+.25*sin(uT*1.7+iA.w*8.)+.5*uS[k].z);}'},
 pulses:{n:10,at:[['iA',4],['iM',4],['iT',2]],mode:'point',data:pulses,fs:DOT,vs:'in vec4 iA,iM;in vec2 iT;uniform float uIn['+NR+'];void main(){int k=int(iM.x);vec3 n=at(iA.xyz,iA.w,k);float s=fract(iT.x+uT*iT.y*(1.+2.2*uS[k].z)),t=mix(s,1.-s,uIn[k]);vec3 p=tether(n,iM.yzw,t);gl_Position=eye(p);'
  +'float g=.16+uS[k].z;gl_PointSize=(4.+9.*g)*uPx*CAM/max(CAM-p.z,.5);vC=mix(uK[k],vec3(1.),.25);vA=g*1.15*smoothstep(0.,.12,s)*smoothstep(1.,.86,s)*uS[k].y*uS[k].x*uIgnite*near(p.z);}'},
 orbit:{n:10,at:[['iO',4],['iU',4],['iW',2]],mode:'point',data:orbit,fs:DOT,vs:'in vec4 iO,iU;in vec2 iW;uniform vec2 uOrb;uniform vec3 uTrail;void main(){float a=iO.x+uT*(iU.z>.5?.075:.028);vec3 u=vec3(iU.x,iU.y,0.),v=vec3(iU.w,iW.x,iW.y);'
  +'vec3 p=uRot*((u*cos(a)+v*sin(a))*iO.y)*vec3(uOrb.x,uOrb.y,uOrb.x*.42)*uZoom+vec3(uShift,0.);gl_Position=eye(p);float c=iU.z*smoothstep(1.15,0.,abs(mod(iO.x,6.2832)-1.7));'
  +'gl_PointSize=(1.+iO.w*230.+c*10.)*uPx*CAM/max(CAM-p.z,.5);vC=mix(vec3(.62,.80,1.),uTrail,c);vA=(iO.z*.95*deep(p.z*.6)+c*1.2)*uIgnite;}'},
 stars:{n:6,at:[['iP',4],['iS',2]],mode:'point',data:stars,fs:DOT,vs:'in vec4 iP;in vec2 iS;uniform mat3 uSky;void main(){vec3 p=uSky*iP.xyz+vec3(uShift*.25,0.);gl_Position=eye(p);gl_PointSize=max(1.6,iS.y*uPx);vC=mix(vec3(.62,.78,1.),vec3(1.,.84,.66),step(4.2,iP.w));vA=iS.x*(.75+.25*sin(uT*1.1+iP.w*5.));}'},
 sats:{n:4,at:[['iP',4]],mode:'point',data:null,fs:DOT,vs:'in vec4 iP;uniform vec3 uHot;void main(){gl_Position=eye(iP.xyz);gl_PointSize=(20.+7.*sin(uT*2.2+iP.x*3.))*iP.w*uPx*CAM/max(CAM-iP.z,.3);vC=uHot;vA=1.5*iP.w*near(iP.z);}'},
 shell:{n:10,at:[['iP',3],['iL',3],['iN',3],['iK',1]],mode:'tris',data:shell,
  vs:'in vec3 iP,iL,iN;in float iK;out vec3 vL,vN;out float vK;void main(){vec3 p=brain(iP);gl_Position=eye(p);vL=iL;vN=uRot*iN;vK=iK;vC=vec3(0.);vA=1.;}',
  // a glassy blue body: the ridges of the folds catch the light, the grooves between them stay dark, and the outline glows
  fs:'in vec3 vL,vN;in float vK;in vec3 vC;in float vA;out vec4 o;uniform vec4 uW[14];uniform vec3 uBrain;uniform float uIgnite,uT;void main(){vec3 n=normalize(vN);float f=0.;vec3 g=vec3(0.);'
  +'if(vK<.5){for(int i=0;i<14;i++){float a=dot(uW[i].xyz,vL)+uW[i].w;f+=cos(a);g-=sin(a)*uW[i].xyz;}}else{float a=vL.y*95.+sin(vL.x*14.+vL.z*9.)*1.4;f=cos(a)*2.5;g=vec3(0.,-sin(a)*95.,0.);}'
  +'float s=abs(f),ridge=sqrt(smoothstep(.15,2.6,s)),groove=1.-smoothstep(.05,.75,s);if(vK<.5&&abs(vL.z)>.5&&vL.x>-.42&&vL.x<.48)groove=max(groove,(1.-smoothstep(.02,.065,abs(vL.y-(.46*vL.x*vL.x-.49*vL.x-.032))))*.9);vec3 bn=normalize(n-.018*(g-dot(g,n)*n));'
  +'float lit=max(dot(bn,normalize(vec3(-.35,.55,.75))),0.),rim=pow(1.-abs(n.z),2.4),spec=pow(max(dot(bn,normalize(vec3(-.2,.4,1.))),0.),24.);'
  +'vec3 c=uBrain*(.01+.09*ridge*(.2+.8*lit))*(1.-.95*groove)+uBrain*rim*rim*(.25+.20*ridge)*(1.-.6*groove)+vec3(.55,.85,1.)*spec*ridge*.30+uBrain*.04*sin(uT*.7+vL.x*3.)*ridge;'
  +'float a=.94*uIgnite;o=vec4(c*a,a);}'},
 glitter:{n:8,at:[['iP',3],['iN',3],['iS',2]],mode:'point',data:glitter,fs:DOT,vs:'in vec3 iP,iN;in vec2 iS;uniform vec3 uBrain;void main(){vec3 p=brain(iP);gl_Position=eye(p);float face=smoothstep(-.25,.30,(uRot*iN).z);'
  +'float tw=pow(.5+.5*sin(uT*(.8+iS.x*2.6)+iS.x*60.),5.),wave=.55+.45*sin(dot(iP,vec3(2.6,1.4,.9))*3.5-uT*1.3);'      // each twinkles at its own pace, and slow waves of light pass over
  +'gl_PointSize=(1.5+iS.y*2.8+tw*1.4)*uPx*mix(1.,uZoom,.5)*CAM/max(CAM-p.z,.5);vC=mix(uBrain,vec3(1.),.30+.45*tw);vA=low(iP.y)*(.38+.9*tw)*wave*(.30+.70*face)*deep(p.z)*uIgnite*(1.+uBusy*.3);}'},
 folds:{n:10,at:[['iA',3],['iB',3],['iW',1],['iN',3]],mode:'line',data:folds,fs:INK,vs:LINE+'in vec3 iA,iB,iN;in float iW;uniform vec3 uB,uA,uBrain;void main(){vec3 a=brain(iA),b=brain(iB);line(a,b,1.25);vec3 m=mix(iA,iB,aQ.x);float z=(uRot*iN).z,face=.10+.90*smoothstep(-.30,.35,z)+.9*pow(1.-abs(z),4.);'
  +'vC=mix(uBrain,vec3(.8,.95,1.),.25+.2*sin(m.x*3.+m.y*2.+uT*.4));vA=low(m.y)*iW*.34*face*deep(mix(a.z,b.z,.5))*uIgnite*(1.+uBusy*.25);}'},
 links:{n:7,at:[['iA',3],['iB',3],['iW',1]],mode:'line',data:links.map(function(l){return neurons[l.a].p.concat(neurons[l.b].p,1)}),fs:INK,vs:LINE+'in vec3 iA,iB;in float iW;uniform vec3 uBrain;void main(){vec3 a=brain(iA),b=brain(iB);line(a,b,.85);vC=mix(uBrain,vec3(1.),.6);vA=low(mix(iA.y,iB.y,aQ.x))*.18*deep(mix(a.z,b.z,.5))*smoothstep(-.1,.25,mix(a.z,b.z,.5)-uShift.x*0.)*uIgnite;}'},
 neurons:{n:5,at:[['iP',4],['iF',1]],mode:'point',data:null,max:Math.max(neurons.length,600),fs:DOT,vs:'in vec4 iP;in float iF;uniform vec3 uBrain;void main(){vec3 p=brain(iP.xyz);gl_Position=eye(p);float f=iP.w;gl_PointSize=(3.+f*18.)*uPx*mix(1.,uZoom,.5)*CAM/max(CAM-p.z,.5);'
  +'vC=mix(uBrain,vec3(1.),.45+f*.5);vA=low(iP.y)*(.40+f*2.6)*(.25+.75*iF)*deep(p.z)*uIgnite;}'},
 sparks:{n:4,at:[['iP',4]],mode:'point',data:null,max:MAXSPARK*3,fs:DOT,vs:'in vec4 iP;uniform vec3 uBrain;void main(){vec3 p=brain(iP.xyz);gl_Position=eye(p);gl_PointSize=(2.+5.*iP.w)*uPx*mix(1.,uZoom,.5)*CAM/max(CAM-p.z,.5);vC=mix(uBrain,vec3(1.),.55);vA=low(iP.y)*iP.w*1.6*deep(p.z)*uIgnite;}'},
 core:{n:0,at:[],mode:'quad',vs:'in vec2 aQ;out vec2 vP;uniform float uR;void main(){vP=vec2(aQ.x*2.-1.,aQ.y);vec3 p=vec3(uShift,0.)+vec3(vP*uR,0.);gl_Position=eye(p);vC=vec3(0.);vA=1.;}',
  fs:'in vec2 vP;in vec3 vC;in float vA;out vec4 o;uniform float uT,uIgnite,uLevel,uBusy;uniform vec3 uA,uB,uE;float h(float n){return fract(sin(n)*43758.5453);}float n1(float x){float i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(h(i),h(i+1.),f);}'
  +'void main(){float r=length(vP);if(r>1.)discard;float a=atan(vP.y,vP.x)/6.2832+.5,L=uLevel*.9+uBusy*.18;'
  // thin flares: noise around the circle, two layers turning against each other
  +'float s=pow(mix(n1(fract(a+uT*.004)*220.),n1(fract(a-uT*.006)*140.+500.),.5),4.)*2.6,edge=1.-smoothstep(.55,1.,r);'
  +'vec2 b=vec2(vP.x*1.12,vP.y-.012);float hot=exp(-dot(b,b)*(760.-380.*L))*(.04+.4*L),near=exp(-r*(24.-7.*L))*(.06+.3*L),mid=exp(-r*9.)*.12,wide=exp(-r*5.6)*.13;'
  // white-hot in the middle, then uB, uA and uE, and then nothing at all
  +'vec3 c=vec3(1.,.98,.95)*hot+mix(uB,vec3(1.),.15)*near+mix(uA,uB,.12)*mid+uE*wide+mix(uA,uB,n1(a*9.)*.8)*s*exp(-r*8.5)*(.46+.5*L);o=vec4(c*uIgnite*edge*(1.+L*.5),0.);}'}
};
// the man: the brain's lines, dust and links over a body of his own, smooth and dark, with a glowing outline
P.mfolds={n:10,at:P.folds.at,mode:'line',data:MAN.folds,fs:INK,vs:P.folds.vs};
P.mglitter={n:8,at:P.glitter.at,mode:'point',data:MAN.glitter,fs:DOT,vs:P.glitter.vs};
P.mlinks={n:7,at:P.links.at,mode:'line',data:MAN.lines,fs:INK,vs:P.links.vs};
P.mshell={n:6,at:[['iP',3],['iN',3]],mode:'tris',data:MAN.shell,vs:'in vec3 iP,iN;out vec3 vN;out float vY;void main(){vec3 p=brain(iP);gl_Position=eye(p);vN=uRot*iN;vY=iP.y;vC=vec3(0.);vA=1.;}',
 fs:'in vec3 vN;in float vY;in vec3 vC;in float vA;out vec4 o;uniform vec3 uBrain,uFade;uniform float uIgnite;void main(){vec3 n=normalize(vN);float rim=pow(1.-abs(n.z),2.2),lit=max(dot(n,normalize(vec3(-.3,.5,.8))),0.);'
 +'vec3 c=uBrain*(.015+.10*lit*lit)+mix(uBrain,vec3(1.),.3)*rim*rim*1.6;float a=.94*uIgnite*(1.-uFade.x*(1.-smoothstep(uFade.y,uFade.z,vY)));o=vec4(c*a,a);}'};
var MANLOW=[-1.2,-.62];                                     // where he fades out at the bottom
var SCREEN='#version 300 es\nin vec2 aQ;out vec2 vU;void main(){vU=vec2(aQ.x,aQ.y*.5+.5);gl_Position=vec4(aQ.x*2.-1.,aQ.y,0.,1.);}';
// BLACK is really black: an OLED screen switches those pixels off. The last faint haze of a glow goes to nothing, and the grain that hides
// steps in it is too fine to light a black pixel. Colours stay full where the light is strong instead of turning milky
var FIN='uniform float uHalt;in vec2 vU;out vec4 o;float h(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}\n'
+'vec4 fin(vec3 c){c*=smoothstep(0.,.08,max(c.r,max(c.g,c.b)));c=1.-exp(-c*1.25);float g=dot(c,vec3(.3,.59,.11));c=max(mix(vec3(g),c,1.22),0.);'
+'c=mix(c,g*vec3(1.3,.26,.34),uHalt*.88);return vec4(c+(h(gl_FragCoord.xy)-.5)/256.,1.);}\n';
var FX={
 shrink:HEAD+'uniform sampler2D uTex;uniform vec2 uStep;uniform float uCut;in vec2 vU;out vec4 o;void main(){vec3 c=texture(uTex,vU+uStep*vec2(-1.,-1.)).rgb+texture(uTex,vU+uStep*vec2(1.,-1.)).rgb+texture(uTex,vU+uStep*vec2(-1.,1.)).rgb+texture(uTex,vU+uStep).rgb;c*=.25;o=vec4(max(c-uCut,0.)*(1.+uCut),1.);}',
 blur:HEAD+'uniform sampler2D uTex;uniform vec2 uStep;in vec2 vU;out vec4 o;void main(){vec3 c=texture(uTex,vU).rgb*.2270;c+=(texture(uTex,vU+uStep*1.3846).rgb+texture(uTex,vU-uStep*1.3846).rgb)*.3162;c+=(texture(uTex,vU+uStep*3.2308).rgb+texture(uTex,vU-uStep*3.2308).rgb)*.0703;o=vec4(c,1.);}',
 join:HEAD+FIN+'uniform sampler2D uTex,uB1,uB2;void main(){o=fin(texture(uTex,vU).rgb+texture(uB1,vU).rgb*.70+texture(uB2,vU).rgb*.70);}'
};
var gl=null,G={},F={},T={},vq=null,WAVE_U=new Float32Array([].concat.apply([],WAVES)),SKIN_FRONT=0x0901;   // gl.CCW
function build(vs,fs){var p=gl.createProgram();[[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]].forEach(function(s){var o=gl.createShader(s[0]);gl.shaderSource(o,s[1]);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(o));gl.attachShader(p,o)});gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));
 var u={},n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);for(var i=0;i<n;i++){var a=gl.getActiveUniform(p,i).name.replace('[0]','');u[a]=gl.getUniformLocation(p,a)}return{p:p,u:u}}
function setup(){
 gl=cv.getContext('webgl2',{alpha:false,antialias:false,depth:false,powerPreference:'high-performance'});if(!gl)return false;
 if('drawingBufferColorSpace' in gl&&window.matchMedia&&matchMedia('(color-gamut:p3)').matches)gl.drawingBufferColorSpace='display-p3';   // purer colours where the screen has them (see js/app.js)
 T={half:gl.getExtension('EXT_color_buffer_float')||gl.getExtension('EXT_color_buffer_half_float')};
 vq=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,vq);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([0,-1,1,-1,0,1,1,1]),gl.STATIC_DRAW);
 Object.keys(P).forEach(function(k){var d=P[k],g=G[k]=build(COMMON+d.vs,HEAD+d.fs);g.vao=gl.createVertexArray();gl.bindVertexArray(g.vao);
  var q=gl.getAttribLocation(g.p,'aQ');if(q>=0){gl.bindBuffer(gl.ARRAY_BUFFER,vq);gl.enableVertexAttribArray(q);gl.vertexAttribPointer(q,2,gl.FLOAT,false,0,0)}
  if(d.at.length){g.buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,g.buf);if(d.data)fill(k);else gl.bufferData(gl.ARRAY_BUFFER,(d.max||MAXSAT)*d.n*4,gl.DYNAMIC_DRAW);
   var off=0;d.at.forEach(function(a){var l=gl.getAttribLocation(g.p,a[0]);if(l>=0){gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,a[1],gl.FLOAT,false,d.n*4,off);if(d.mode==='line')gl.vertexAttribDivisor(l,1)}off+=a[1]*4})}});
 Object.keys(FX).forEach(function(k){var g=F[k]=build(SCREEN,FX[k]);g.vao=gl.createVertexArray();gl.bindVertexArray(g.vao);var l=gl.getAttribLocation(g.p,'aQ');gl.bindBuffer(gl.ARRAY_BUFFER,vq);gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,2,gl.FLOAT,false,0,0)});
 gl.disable(gl.DEPTH_TEST);return true}
function fill(k){var d=P[k],g=G[k];if(!gl||!g||!g.buf)return;var flat=new Float32Array(d.data.length*d.n);d.data.forEach(function(r,i){flat.set(r,i*d.n)});gl.bindBuffer(gl.ARRAY_BUFFER,g.buf);gl.bufferData(gl.ARRAY_BUFFER,flat,gl.STATIC_DRAW);g.count=d.data.length}
function target(w,h){var t=gl.createTexture(),f=gl.createFramebuffer();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,T.half?gl.RGBA16F:gl.RGBA8,w,h,0,gl.RGBA,T.half?gl.HALF_FLOAT:gl.UNSIGNED_BYTE,null);
 [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]].forEach(function(p){gl.texParameteri(gl.TEXTURE_2D,p[0],p[1])});
 gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);return{t:t,f:f,w:w,h:h}}
var px=1,glow=false;
function resize(){                                         // the drawing surface follows the window, the screen's sharpness and the quality level
 px=Math.min(window.devicePixelRatio||1,QUALITY[q].dpr,Math.sqrt(9e6/(W*H)));var w=Math.max(2,Math.round(W*px)),h=Math.max(2,Math.round(H*px));if(cv.width===w&&cv.height===h&&glow===QUALITY[q].bloom)return;
 cv.width=w;cv.height=h;glow=QUALITY[q].bloom;if(!gl)return;
 ['full','a1','b1','a2','b2'].forEach(function(k){if(T[k]){gl.deleteTexture(T[k].t);gl.deleteFramebuffer(T[k].f);T[k]=null}});
 if(glow){T.full=target(w,h);var w4=Math.max(2,w>>2),h4=Math.max(2,h>>2),w8=Math.max(2,w>>4),h8=Math.max(2,h>>4);T.a1=target(w4,h4);T.b1=target(w4,h4);T.a2=target(w8,h8);T.b2=target(w8,h8);
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE){T.half=null;q=0;glow=false;dirty=true}}}   // no room for the glow: go without
function pass(name,to,tex,sx,sy,cut){var g=F[name];gl.bindFramebuffer(gl.FRAMEBUFFER,to?to.f:null);gl.viewport(0,0,to?to.w:cv.width,to?to.h:cv.height);gl.useProgram(g.p);gl.bindVertexArray(g.vao);
 (Array.isArray(tex)?tex:tex?[tex]:[]).forEach(function(t,i){gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,t.t);gl.uniform1i(g.u[['uTex','uB1','uB2'][i]],i)});
 if(g.u.uStep)gl.uniform2f(g.u.uStep,sx,sy);if(g.u.uCut)gl.uniform1f(g.u.uCut,cut||0);
 if(g.u.uHalt)gl.uniform1f(g.u.uHalt,halt);
 gl.drawArrays(gl.TRIANGLE_STRIP,0,4)}
function satAt(s){var t=time*s.v+s.a,r=s.r*s.on;return spot([Math.cos(t)*r,Math.sin(t*.9+s.b)*.42*r+.12/cur.Y,Math.sin(t)*r*.7/cur.Z])}
function paint(){
 var n=NR,C=new Float32Array(n*3),K=new Float32Array(n*3),S=new Float32Array(n*4),I=new Float32Array(n);
 reg.forEach(function(g,k){C.set(g.C,k*3);K.set(g.c,k*3);S.set([g.open,g.light,g.act,g.spin],k*4);I[k]=g.inward?1:0});
 var m=columns(rot),far=columns(rows(mul(about(0,time*.006+yaw*.35,0),sky)));
 gl.disable(gl.BLEND);
 gl.bindFramebuffer(gl.FRAMEBUFFER,glow?T.full.f:null);gl.viewport(0,0,cv.width,cv.height);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);
 var sat=sats.slice(0,MAXSAT).map(function(s){var p=satAt(s);return[p[0]*cur.z+cur.x,p[1]*cur.z+cur.y,p[2]*cur.z,Math.min(1,s.on*1.2)]});
 var br=brainSize(),live=[];sparks.forEach(function(s){var a=neurons[s.a].p,b=neurons[s.b].p;for(var j=0;j<3;j++){var t=s.t-j*.09;if(t<0)break;   // a spark and its short tail
  live.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t,Math.min(1,s.t*6)*Math.min(1,(1-s.t)*5)*(1-j*.36)])}});
 var swap=FORM==='man'?{shell:'mshell',glitter:'mglitter',links:'mlinks',folds:'mfolds'}:{};
 ['stars','orbit','rays','tethers','core','shell','glitter','links','folds','neurons','sparks','wires','dots','pulses','sats'].forEach(function(k0){
  var k=swap[k0]||k0,g=G[k],u=g.u,d=P[k];gl.useProgram(g.p);gl.bindVertexArray(g.vao);
  if(u.uRot)gl.uniformMatrix3fv(u.uRot,false,m);if(u.uSky)gl.uniformMatrix3fv(u.uSky,false,far);
  if(u.uC)gl.uniform3fv(u.uC,C);if(u.uK)gl.uniform3fv(u.uK,K);if(u.uS)gl.uniform4fv(u.uS,S);if(u.uIn)gl.uniform1fv(u.uIn,I);
  gl.uniform1f(u.uT,time);gl.uniform1f(u.uBlob,cur.blob);gl.uniform1f(u.uZoom,cur.z);gl.uniform1f(u.uPx,px);gl.uniform1f(u.uIgnite,/^(core|rays|shell|glitter|folds|links|neurons|sparks)$/.test(k0)?ignite*glare:ignite);if(u.uFade)gl.uniform3f(u.uFade,FORM==='man'?1:0,MANLOW[0],MANLOW[1]);gl.uniform1f(u.uBusy,busy);gl.uniform2f(u.uRes,cv.width,cv.height);gl.uniform2f(u.uShift,cur.x,cur.y);
  if(u.uBr)gl.uniform1f(u.uBr,br);if(u.uBrain)gl.uniform3fv(u.uBrain,brainCol);if(u.uW)gl.uniform4fv(u.uW,WAVE_U);if(u.uA&&k!=='core')gl.uniform3fv(u.uA,tintA);
  if(k==='neurons'){var nb=new Float32Array(neurons.length*5);neurons.forEach(function(n,i){var z=rot[6]*n.n[0]+rot[7]*n.n[1]+rot[8]*n.n[2];nb.set(n.p,i*5);nb[i*5+3]=n.f;nb[i*5+4]=Math.max(0,Math.min(1,(z+.3)/.6))});gl.bindBuffer(gl.ARRAY_BUFFER,g.buf);gl.bufferSubData(gl.ARRAY_BUFFER,0,nb);gl.drawArrays(gl.POINTS,0,neurons.length);return}
  if(k==='sparks'){if(!live.length)return;gl.bindBuffer(gl.ARRAY_BUFFER,g.buf);gl.bufferSubData(gl.ARRAY_BUFFER,0,new Float32Array([].concat.apply([],live)));gl.drawArrays(gl.POINTS,0,live.length);return}
  if(u.uOrb)gl.uniform2f(u.uOrb,cur.X,Math.max(cur.Y,cur.X*.5));if(u.uTrail)gl.uniform3fv(u.uTrail,trail);if(u.uB)gl.uniform3fv(u.uB,tintB);if(u.uHot)gl.uniform3f(u.uHot,1,.12,.34);
  if(k==='core'){gl.uniform1f(u.uR,1.75*Math.min(1,.55+.45*W/H)*(.4+.6*ignite)*Math.pow(cur.z,.6)*(1+level*.25));gl.uniform1f(u.uLevel,Math.min(1,level+listen*.12));gl.uniform3fv(u.uA,brainCol);gl.uniform3fv(u.uE,brainCol);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);return}
  if(k==='sats'){if(!sat.length)return;gl.bindBuffer(gl.ARRAY_BUFFER,g.buf);gl.bufferSubData(gl.ARRAY_BUFFER,0,new Float32Array([].concat.apply([],sat)));gl.drawArrays(gl.POINTS,0,sat.length);return}
  if(k==='mshell'){gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);gl.enable(gl.CULL_FACE);gl.cullFace(gl.BACK);gl.frontFace(SKIN_FRONT);gl.drawArrays(gl.TRIANGLES,0,g.count);gl.disable(gl.CULL_FACE);gl.blendFunc(gl.ONE,gl.ONE);return}
  if(k==='shell'){gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);gl.enable(gl.CULL_FACE);gl.cullFace(gl.BACK);gl.frontFace(SKIN_FRONT);   // covers what is behind it; only the side facing you, the far parts first
   SKIN.map(function(p){return[rot[6]*p.mid[0]+rot[7]*p.mid[1]+rot[8]*p.mid[2],p]}).sort(function(a,b){return a[0]-b[0]}).forEach(function(e){gl.drawArrays(gl.TRIANGLES,e[1].from,e[1].count)});
   gl.disable(gl.CULL_FACE);gl.blendFunc(gl.ONE,gl.ONE);return}
  if(d.mode==='line')gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,g.count);else gl.drawArrays(gl.POINTS,0,g.count)});
 if(!glow)return;
 gl.disable(gl.BLEND);var f=T.full;                        // the glow: shrink the picture, blur it, add it back
 pass('shrink',T.a1,f,1/f.w,1/f.h,.12);pass('blur',T.b1,T.a1,1/T.a1.w,0);pass('blur',T.a1,T.b1,0,1/T.a1.h);
 pass('shrink',T.a2,T.a1,1/T.a1.w,1/T.a1.h,0);pass('blur',T.b2,T.a2,1/T.a2.w,0);pass('blur',T.a2,T.b2,0,1/T.a2.h);
 pass('join',null,[f,T.a1,T.a2])}

/* ---- WITHOUT WEBGL2 ---- the same network, fewer lines, no glow */
var flat=null;
function paintFlat(){
 var c=flat,s=px;c.setTransform(s,0,0,s,0,0);c.globalCompositeOperation='source-over';c.fillStyle='#000';c.fillRect(0,0,W,H);
 c.globalCompositeOperation='lighter';var o=screen([0,0,0]),lit=ignite*glare,big=Math.min(W,H)*.42*(.4+.6*lit);
 function rgb(v,a){return'rgba('+v.map(function(x){return Math.round(x*255)}).join()+','+a+')'}
 function pos(n,g){var a=g.spin,ca=Math.cos(a),sa=Math.sin(a),x=n[0]*ca-n[2]*sa,z=n[0]*sa+n[2]*ca,b=cur.blob*(.15+.85*g.open),o=turn([x*b,n[1]*b,z*b]);return screen([g.C[0]*g.open+o[0],g.C[1]*g.open+o[1],g.C[2]*g.open+o[2]])}
 c.fillStyle='#cfe0ff';for(var i=0;i<stars.length;i+=4){var t=stars[i],p=screen([t[0]*.42,t[1]*.42,-2.5]);c.globalAlpha=t[4]*.6;c.fillRect(p[0],p[1],1.3,1.3)}c.globalAlpha=1;
 reg.forEach(function(g,k){
  c.strokeStyle=rgb(g.c,(.12+.25*g.act)*g.light*ignite);c.lineWidth=.8;c.beginPath();for(var i=0;i<tethers.length;i+=18)if(tethers[i][4]===k){var e=pos(tethers[i],g);c.moveTo(o[0],o[1]);c.lineTo(e[0],e[1])}c.stroke();
  c.strokeStyle=rgb(g.c,(.62+.38*g.act)*g.light);c.lineWidth=1.1;c.beginPath();for(i=0;i<wires.length;i++)if(wires[i][8]===k){var a=pos(wires[i],g),b=pos(wires[i].slice(4),g);c.moveTo(a[0],a[1]);c.lineTo(b[0],b[1])}c.stroke()});
 c.lineWidth=.7;rays.forEach(function(r){var e=screen(turn([r[0]*r[3]*.6,r[1]*r[3]*.6,r[2]*r[3]*.3]));c.strokeStyle=rgb(reg[r[6]].c,.12*r[5]*lit);c.beginPath();c.moveTo(o[0],o[1]);c.lineTo(e[0],e[1]);c.stroke()});
 var g=c.createRadialGradient(o[0],o[1],0,o[0],o[1],big);g.addColorStop(0,rgb(tintB,.45*lit));g.addColorStop(.07,rgb(tintB,.35*lit));g.addColorStop(.15,rgb(tintA,.50*lit));g.addColorStop(.36,rgb(tintE,.17*lit));g.addColorStop(1,rgb(tintE,0));c.fillStyle=g;c.fillRect(o[0]-big,o[1]-big,big*2,big*2);
 var br=brainSize();function bp(p){return screen(turn([p[0]*br,p[1]*br,p[2]*br]))}
 c.strokeStyle=rgb(tintB,.45*lit);c.lineWidth=.8;c.beginPath();var fl=FORM==='man'?MAN.folds:folds;for(i=0;i<fl.length;i++){var a=bp(fl[i]),b=bp(fl[i].slice(3));c.moveTo(a[0],a[1]);c.lineTo(b[0],b[1])}c.stroke();
 neurons.forEach(function(n){if(n.f<.08)return;var p=bp(n.p);c.fillStyle='rgba(255,246,230,'+(n.f*lit)+')';c.beginPath();c.arc(p[0],p[1],1+n.f*3,0,TAU);c.fill()});
 c.fillStyle=rgb(tintB,lit);sparks.forEach(function(s){var a=neurons[s.a].p,b=neurons[s.b].p,t=s.t,p=bp([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t]);c.fillRect(p[0]-1,p[1]-1,2,2)});
 sats.forEach(function(s){var p=screen(satAt(s));c.fillStyle='rgba(255,31,87,'+s.on+')';c.beginPath();c.arc(p[0],p[1],4,0,TAU);c.fill()});
 if(halt>.02){c.globalCompositeOperation='source-over';c.fillStyle='rgba(0,0,0,'+(.55*halt)+')';c.fillRect(0,0,W,H)}}

/* ---- START ---- before anything listens to the canvas, because a failed one has to be swapped for a fresh one */
try{if(!setup())gl=null}catch(e){if(window.console)console.warn('Network drawn flat:',e.message);gl=null}
if(!gl){flat=cv.getContext('2d');if(!flat){var c2=cv.cloneNode();cv.parentNode.replaceChild(c2,cv);cv=c2;flat=cv.getContext('2d')}}

/* ---- LOOP ---- */
function frame(now){
 requestAnimationFrame(frame);if(document.hidden||!cur){last=now;return}
 var gap=now-last;if(gap<(flat?30:14))return;                // at most 60 pictures a second, 30 without WebGL
 last=now;var dt=Math.min(gap/1000,.06);if(dirty){dirty=false;resize()}
 step(dt);place(dt);if(gl)paint();else if(flat)paintFlat();
 // QUALITY: a second or so of slow frames makes the picture simpler
 if(gl&&now>2500&&gap<400){sum+=gap;if(++frames>=30||(sum>1500&&frames>5)){if(sum/frames>42&&q>0){q--;dirty=true}frames=sum=0}}}

/* ---- YOU ---- drag to turn it, all the way round in any direction; it stays the way you leave it. A double click on an empty spot turns it
 * back to the front. The wheel or two fingers zoom, and two fingers can twist it too */
var fingers={},two=null,moved=0,lastMove=0,tapped=0;
window.addEventListener('pointermove',function(e){if(e.pointerType==='mouse'){if(held===e.pointerId&&!(e.buttons&1))up(e);ptr[0]=e.clientX/W*2-1;ptr[1]=e.clientY/H*2-1}
 var f=fingers[e.pointerId];if(!f)return;var dx=e.clientX-f[0],dy=e.clientY-f[1];f[0]=e.clientX;f[1]=e.clientY;moved+=Math.abs(dx)+Math.abs(dy);var ks=Object.keys(fingers),gap=Math.max(8,e.timeStamp-lastMove)/1000;lastMove=e.timeStamp;   // the moment you moved, not when a slow computer gets round to it
 if(moved>=6){aim=back=null;document.body.classList.add('grab');var on=document.activeElement;if(on&&on.classList.contains('node'))on.blur()}   // from here on it's a drag, not a click
 if(ks.length>1){var was=two;two=pair();zoom(two[0]/was[0]);turnIt(0,0,Math.atan2(Math.sin(was[1]-two[1]),Math.cos(was[1]-two[1])));spin=[0,0];return}
 if(pinned){spin=[0,0];return}
 var k=Math.max(.0052,3.6/Math.min(W,H));turnIt(dy*k,dx*k,0);spin=[spin[0]*.5+dy*k/gap*.5,spin[1]*.5+dx*k/gap*.5]});               // a small screen takes no more swipes than a big one
function zoom(k){userZoom=Math.max(.75,Math.min(1.6,userZoom*k))}
function pair(){var k=Object.keys(fingers),a=fingers[k[0]],b=fingers[k[1]];return b?[Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1])),Math.atan2(b[1]-a[1],b[0]-a[0])]:null}   // two fingers: how far apart, and which way they point
function down(e){if(e.button)return;if(held===null)moved=0;fingers[e.pointerId]=[e.clientX,e.clientY];held=e.pointerId;lastMove=e.timeStamp;two=pair();spin=[0,0];if(e.target===cv)document.body.classList.add('grab')}
function up(e){if(!fingers[e.pointerId])return;delete fingers[e.pointerId];two=pair();if(Object.keys(fingers).length)return;
 held=null;document.body.classList.remove('grab');setTimeout(function(){if(held===null)moved=0},80);var fast=Math.hypot(spin[0],spin[1]);
 spin=still||e.timeStamp-lastMove>90?[0,0]:spin.map(function(v){return v*Math.min(1,9/(fast||1))});          // let go while moving and it runs on for a moment
 if(moved>=6||e.type!=='pointerup'||e.target!==cv)return;
 if(e.timeStamp-tapped<350){tapped=0;aim=FRONT;back=null;userZoom=1}else tapped=e.timeStamp;
 if(NET.onempty)NET.onempty()}
cv.addEventListener('pointerdown',down);
window.addEventListener('pointerup',up);window.addEventListener('pointercancel',up);
cv.addEventListener('wheel',function(e){e.preventDefault();zoom(Math.exp(-e.deltaY*.0011))},{passive:false});
nodes.forEach(function(b){var g=find(b.dataset.open);b.addEventListener('pointerdown',down);                // a drag may start on a label as well, and then it isn't a click
 b.addEventListener('click',function(e){if(e.detail&&moved>=6){e.preventDefault();e.stopImmediatePropagation()}},true);
 ['pointerenter','focus'].forEach(function(n){b.addEventListener(n,function(){g.hover=true})});['pointerleave','blur'].forEach(function(n){b.addEventListener(n,function(){g.hover=false})})});
window.addEventListener('resize',layout);if(document.fonts&&document.fonts.ready)document.fonts.ready.then(layout);
if(window.ResizeObserver){var ro=new ResizeObserver(layout);[topbar,talk,panel].forEach(function(e){if(e)ro.observe(e)})}

var NET=window.NET={
 regions:reg.map(function(g){return g.id}),onempty:null,
 open:function(id,on){(id?[find(id)]:reg).forEach(function(g){if(g){g.want=on?1:0;if(on)g.until=performance.now()+900;else g.open=0}})},
 ignite:function(v,now){igniteTo=v;if(now)ignite=v},
 focus:function(id){var was=focus;focus=id&&find(id)?id:null;layout();if(focus===was)return;                       // an open region is seen from the front; closed again, it all stands as you had it
  if(pinned)return;if(focus){if(!was)back=aim||you;aim=FRONT;spin=[0,0]}else if(back){aim=back;back=null}},
 use:function(id,secs){var g=find(id);if(!g)return;g.until=performance.now()+(secs||3)*1000;g.inward=true;trail=g.c;setTimeout(function(){if(performance.now()>=g.until)g.inward=false},(secs||3)*1000+50)},
 mood:function(s){mood=/THINKING|PLANNING|EXECUTING/.test(s);listen=s==='LISTENING'?1:0},
 waiting:function(n){var on=sats.filter(function(s){return!s.gone});while(on.length<Math.min(n,MAXSAT)){var i=on.length,s={a:i*2.1+.6,b:i*1.3,r:1.28+i*.13,v:.16+i*.035,on:0};on.push(s);sats.push(s)}while(on.length>n)on.pop().gone=true},
 halt:function(on){halted=!!on},
 // pin: true holds the network still while hand control is on: it stays exactly as it is, even when a region opens
 pin:function(on){pinned=!!on;if(pinned){spin=[0,0];aim=back=null}},
 // feel: danger, good, warn, think or listen, for secs seconds (0: until the next call); null goes back to the palette
 feel:function(name,secs){feeling=FEEL[name]?{name:name,until:secs?performance.now()+secs*1000:0}:{name:null,until:0}},
 // form: 'brain' or 'man', which shape Jarvis takes in the middle. The man is worked out the first time he is asked for
 form:function(f){f=f==='man'?'man':'brain';if(f===FORM)return;if(f==='man'){buildMan();['mshell','mglitter','mfolds','mlinks'].forEach(fill)}
  FORM=f;neurons=f==='man'?MAN.neurons:BRAIN.neurons;sparks.length=0;ignite=Math.min(ignite,.3)},   // he grows in, the way the core does at the start
 tint:function(a,b,e){tintA=hex(a);tintB=hex(b);if(e)tintE=hex(e)},
 state:function(){return{webgl:!!gl,quality:q,focus:focus,turn:you.slice(),zoom:userZoom,regions:reg.map(function(g){return{id:g.id,open:+g.open.toFixed(2),act:+g.act.toFixed(2),at:screen(g.C)}}),colour:brainCol.map(function(v){return+v.toFixed(2)}),feeling:feeling.name,satellites:sats.filter(function(s){return!s.gone}).length,form:FORM,pinned:pinned,brain:{neurons:neurons.length,links:FORM==='man'?MAN.links.length:links.length,sparks:sparks.length,fired:fired},halted:halted,frame:time}}
};
cv.addEventListener('webglcontextlost',function(e){e.preventDefault();gl=null});cv.addEventListener('webglcontextrestored',function(){try{if(setup()){glow=null;dirty=true}}catch(e){}});
layout();requestAnimationFrame(frame);
})();
