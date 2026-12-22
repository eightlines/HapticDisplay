#pragma once
#include <Arduino.h>
// The web page. Fully self-contained, so it also works on the knob's own access point.
const char index_html[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#131615">
<title>Haptic Knob</title>
<link rel="icon" href="data:,">
<style>
:root{color-scheme:dark;--bg:#131615;--panel:#1c201f;--ink:#e9eceb;--soft:#9ea8a5;--line:#2e3432;--track:#3a413f;--accent:#4fc3ae;--on-accent:#08221d;--warn:#e8b25c;--bad:#ff8a80}
*{box-sizing:border-box;margin:0}
body{font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink);font-variant-numeric:tabular-nums}
main{max-width:1000px;margin:0 auto;padding:20px}
header{display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin-bottom:20px}
h1{font-size:20px;font-weight:650;letter-spacing:-.01em}
#state{color:var(--soft);flex:1;min-width:180px}
#state b{font-weight:600;color:var(--ink)}
#state[data-s=on] b{color:var(--accent)}#state[data-s=fault] b,#state[data-s=offline] b{color:var(--bad)}#state[data-s=waiting] b,#state[data-s=calibrating] b{color:var(--warn)}
button{font:inherit;font-weight:600;border-radius:6px;padding:9px 16px;min-height:42px;cursor:pointer;border:1px solid var(--track);background:var(--panel);color:var(--ink)}
button:hover{border-color:var(--soft)}
button.primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
button:disabled{opacity:.5;cursor:default}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.cols{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:20px;align-items:start}
section{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:20px}
h2{font-size:15px;font-weight:650}
svg{display:block;width:100%;max-width:320px;margin:8px auto 16px}
.tick{stroke:var(--track);stroke-width:2.5;stroke-linecap:round}.tick.here{stroke:var(--accent);stroke-width:5}
#num{font-size:54px;font-weight:600;fill:var(--ink);text-anchor:middle}#of{font-size:14px;fill:var(--soft);text-anchor:middle}
dl{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid var(--line);padding-top:14px}
dt{color:var(--soft);font-size:13px}dd{margin:0;font-size:17px;font-weight:600}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:6px}
#saved{color:var(--soft);font-size:13px}#saved.bad{color:var(--bad)}
.row{padding:12px 0;border-bottom:1px solid var(--line)}
.row label{display:flex;justify-content:space-between;align-items:center;gap:12px;font-weight:550}
.row small{display:block;font-weight:400;color:var(--soft);font-size:13px}
input[type=number]{font:inherit;width:84px;padding:6px 8px;text-align:right;border:1px solid var(--track);border-radius:6px;background:var(--bg);color:var(--ink)}
input[type=range]{width:100%;height:28px;accent-color:var(--accent);margin-top:2px}
input[type=checkbox]{width:20px;height:20px;accent-color:var(--accent)}
.foot{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding-top:16px}
#push{color:var(--soft);font-size:14px}#push b{color:var(--ink)}
details{margin-top:20px;color:var(--soft);font-size:14px}summary{cursor:pointer;padding:6px 0}
details p{padding:4px 0}code{font:13px ui-monospace,Consolas,monospace;color:var(--ink)}
@media (max-width:760px){.cols{grid-template-columns:minmax(0,1fr)}main{padding:14px}svg{max-width:250px}}
</style>
</head>
<body>
<main>
<header>
  <h1>Haptic Knob</h1>
  <div id="state" role="status"><b>Connecting</b></div>
  <button id="power" disabled>Turn motor on</button>
</header>
<div class="cols">
  <section aria-label="Position">
    <h2>Position</h2>
    <svg viewBox="0 0 300 300" role="img" aria-label="Knob position">
      <g id="ticks"></g>
      <circle cx="150" cy="150" r="104" fill="var(--bg)" stroke="var(--line)"/>
      <g id="needle"><line x1="150" y1="54" x2="150" y2="78" stroke="var(--accent)" stroke-width="6" stroke-linecap="round"/></g>
      <text id="num" x="150" y="164">–</text><text id="of" x="150" y="190"></text>
    </svg>
    <dl><div><dt>Angle</dt><dd id="angle">–</dd></div><div><dt>Speed</dt><dd id="speed">–</dd></div><div><dt>Supply</dt><dd id="vm">–</dd></div></dl>
  </section>
  <section aria-label="Feel">
    <div class="top"><h2>Feel</h2><span id="saved" role="status"></span></div>
    <div id="rows"></div>
    <div class="row"><label for="reversed"><span>Reverse direction<small>If the display turns the opposite way to the knob</small></span><input type="checkbox" id="reversed"></label></div>
    <div class="foot"><span id="push"></span><button id="reset">Restore defaults</button></div>
  </section>
</div>
<details><summary>API for other software</summary>
  <p><code>GET /api/data</code> position, speed, supply and motor state</p>
  <p><code>GET /api/params</code> current settings</p>
  <p><code>POST /api/params</code> change settings, as JSON</p>
  <p><code>POST /api/motor?on=1</code> or <code>on=0</code> turn the motor on or off</p>
  <p><code>POST /api/reset</code> restore the default settings</p>
</details>
</main>
<script>
const $=id=>document.getElementById(id);
const F=[
 ['numDetents','Detents','Positions per turn',2,36,1],
 ['detentStrength','Strength','Overall force',0,5,.1],
 ['springStiffness','Stiffness','How sharply it pulls into place',.1,3,.1],
 ['damping','Damping','Higher settles faster, with less bounce',0,.2,.005],
 ['deadZone','Dead zone','Rest area at each detent, in radians',0,.2,.01],
 ['overshootAllow','Elasticity','Higher holds on longer before letting go',.1,1,.05]];
$('rows').innerHTML=F.map(([k,n,h,a,b,s])=>`<div class="row"><label for="${k}"><span>${n}<small>${h}</small></span><input type="number" id="${k}" min="${a}" max="${b}" step="${s}"></label><input type="range" id="${k}R" aria-label="${n}" min="${a}" max="${b}" step="${s}"></div>`).join('');
let P=null,D=null,timer=0,edits=0,sending=false,fails=0,shown=null,goal=0,drawn=0,lastState='',powerBusy=false;
async function call(url,opt={}){
  const c=new AbortController(),t=setTimeout(()=>c.abort(),3000);
  try{const r=await fetch(url,{...opt,signal:c.signal});if(!r.ok)throw Error(r.status);return await r.json()}finally{clearTimeout(t)}
}
function note(t,bad){$('saved').textContent=t;$('saved').className=bad?'bad':''}
function show(p){P=p;for(const [k] of F){const v=+(+p[k]).toFixed(3);if(document.activeElement!==$(k))$(k).value=v;$(k+'R').value=v}$('reversed').checked=p.reversed;push();ticks()}
function push(){
  const o=P.overshootAllow,s=P.detentStrength,raw=(o>=.5?1:Math.sin(Math.PI*o))*s*P.springStiffness,m=1.5*s;
  const v=m?m*Math.tanh(raw/m):0,cap=P.maxVolts;
  $('push').innerHTML=`Peak push <b>${Math.min(v,cap).toFixed(2)} V</b>`+(v>=cap?', at the safety limit':` of ${cap.toFixed(1)} V`);
}
function ticks(){
  const n=P.numDetents;if(drawn===n)return;drawn=n;shown=null;let h='';
  for(let i=0;i<n;i++)h+=`<line class="tick" x1="150" y1="14" x2="150" y2="32" transform="rotate(${i*360/n} 150 150)"/>`;
  $('ticks').innerHTML=h;
}
function edit(k,v){P[k]=v;edits++;push();ticks();note('Applying…');clearTimeout(timer);timer=setTimeout(send,150)}
async function send(){
  if(sending){timer=setTimeout(send,100);return}
  sending=true;const at=edits;
  try{const p=await call('/api/params',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(P)});if(at===edits){show(p);note('Saving…')}}
  catch(e){note('Not applied. Check the connection and try again.',true)}
  sending=false;
}
for(const [k,,,a,b] of F){
  $(k+'R').oninput=e=>{if(P){$(k).value=e.target.value;edit(k,+e.target.value)}};
  $(k).onchange=e=>{if(!P)return;let v=parseFloat(e.target.value);if(isNaN(v))v=P[k];v=Math.min(b,Math.max(a,v));if(k==='numDetents')v=Math.round(v);e.target.value=v;$(k+'R').value=v;edit(k,v)};
}
$('reversed').onchange=e=>P&&edit('reversed',e.target.checked);
$('reset').onclick=async()=>{if(!confirm('Restore all feel settings to their defaults?'))return;clearTimeout(timer);edits++;try{show(await call('/api/reset',{method:'POST'}));note('Saving…')}catch(e){note('Could not restore defaults.',true)}};
$('power').onclick=async()=>{powerBusy=true;$('power').disabled=true;try{await call('/api/motor?on='+(D.state==='on'?0:1),{method:'POST'})}catch(e){}setTimeout(()=>{powerBusy=false;lastState=''},400)};
const S={on:['Motor on',''],off:['Motor off',''],waiting:['Waiting for power','Connect 12 V to start'],calibrating:['Calibrating','Keep hands off the knob'],fault:['Motor stopped','']};
function state(s,extra){
  const key=s+extra;if(key===lastState)return;lastState=key;
  const [t,h]=S[s]||['No connection','Trying again'];$('state').dataset.s=s;
  $('state').innerHTML=`<b>${t}</b>`;const x=extra||h;if(x)$('state').append(' · '+x);
  const b=$('power');b.textContent=s==='on'?'Turn motor off':s==='fault'?'Restart motor':'Turn motor on';
  b.className=s==='on'?'':'primary';b.disabled=powerBusy||!['on','off','fault'].includes(s);
}
async function poll(){
  try{
    if(!P)show(await call('/api/params'));
    const d=D=await call('/api/data');fails=0;
    state(d.state,d.state==='fault'?d.reason:'');
    goal=d.angle*180/Math.PI;
    $('num').textContent=d.detent;$('of').textContent='of '+d.numDetents;
    $('angle').textContent=(goal%360).toFixed(1)+'°';$('speed').textContent=(Math.abs(d.velocity)<.15?0:d.velocity).toFixed(1)+' rad/s';$('vm').textContent=d.vm.toFixed(1)+' V';
    if(d.numDetents===drawn)[...$('ticks').children].forEach((t,i)=>t.classList.toggle('here',i===d.detent-1));
    if(d.saved&&$('saved').textContent==='Saving…')note('Saved');
  }catch(e){if(++fails>2){state('offline','');P=fails>5?null:P}}
  setTimeout(poll,document.hidden?1000:fails?1000:100);
}
const still=matchMedia('(prefers-reduced-motion:reduce)');
(function draw(){
  if(shown===null||still.matches)shown=goal;else shown+=(((goal-shown)%360+540)%360-180)*.3;
  $('needle').setAttribute('transform',`rotate(${shown} 150 150)`);requestAnimationFrame(draw);
})();
poll();
</script>
</body>
</html>
)rawliteral";
