#!/usr/bin/env node
// Drives a Google Voice call tab over CDP: captures far-end audio, injects speech, sends DTMF.
// stdin: JSON lines {op:"nav",url}|{op:"eval",js}|{op:"quit"}|{op:"quit"} ; stdout: "A <b64>" audio, "R <text>" results
const H=(process.env.GV_CDP_URL||'http://127.0.0.1:19222'),http=require('http');
const rq=(p,m='GET')=>new Promise((r,j)=>{const q=http.request(H+p,{method:m,headers:{Host:'localhost'}},s=>{let d='';s.on('data',c=>d+=c);s.on('end',()=>r(d))});q.on('error',j);q.end()});
const inj=`(()=>{if(window.__h)return;window.__h=1;const md=navigator.mediaDevices;
const mk=()=>{const c=new AudioContext();c.resume();const d=c.createMediaStreamDestination();const g=c.createGain();g.gain.value=0;const o=c.createOscillator();o.connect(g).connect(d);o.start();window.__mics=(window.__mics||[]);window.__mics.push({c,d});return d.stream};window.__say=async b=>{const out=[];for(const m of (window.__mics||[])){if(m.d.stream.getAudioTracks()[0].readyState!=='live')continue;await m.c.resume();const a=Uint8Array.from(atob(b),x=>x.charCodeAt(0));const u=await m.c.decodeAudioData(a.buffer);const n=m.c.createBufferSource();n.buffer=u;const g=m.c.createGain();g.gain.value=1.6;n.connect(g).connect(m.d);n.start(m.c.currentTime+.15);out.push(m.c.state+' '+u.duration.toFixed(1)+'s')}
const st=async()=>{const r=[];for(const p of (window.__pcs||[])){if(p.connectionState==='closed')continue;(await p.getStats()).forEach(x=>{if(x.type==='media-source'&&x.kind==='audio')r.push((x.totalAudioEnergy||0).toFixed(4))});p.getSenders().forEach(q=>q.track&&r.push(q.track.enabled+'/'+q.track.muted+'/'+(window.__mics||[]).some(m=>m.d.stream.getAudioTracks()[0].id===q.track.id)))}return r};
const s0=await st();await new Promise(r=>setTimeout(r,1300));return JSON.stringify({mics:out,before:s0,after:await st()})};
md.getUserMedia=async()=>mk();md.enumerateDevices=async()=>[['audioinput','Silent mic'],['audiooutput','Default']].map(([k,l])=>({kind:k,label:l,deviceId:'default',groupId:'g',toJSON(){return this}}));
const O=window.RTCPeerConnection;window.RTCPeerConnection=class extends O{constructor(...a){super(...a);(window.__pcs=window.__pcs||[]).push(this);this.addEventListener('track',e=>{if(e.track.kind!=='audio')return;const s=new MediaStream([e.track]);const au=new Audio();au.muted=true;au.srcObject=s;au.play().catch(()=>{});
const r=new MediaRecorder(s,{mimeType:'audio/webm;codecs=opus'});r.ondataavailable=async v=>{if(!v.data.size)return;const b=new Uint8Array(await v.data.arrayBuffer());let t='';b.forEach(x=>t+=String.fromCharCode(x));window.__aud(btoa(t))};r.start(700);window.__aud('NEW')})}};})()`;
(async()=>{const t=JSON.parse(await rq('/json/new?about:blank','PUT'));const ws=new WebSocket(t.webSocketDebuggerUrl.replace(/ws:\/\/[^/]+/,H.replace(/^http/,'ws')));let id=0;const P={};
ws.onmessage=e=>{const m=JSON.parse(e.data);if(P[m.id]){P[m.id](m.result||m.error);delete P[m.id]}else if(m.method==='Runtime.bindingCalled'&&m.params.name==='__aud')console.log('A '+m.params.payload)};
await new Promise(r=>ws.onopen=r);const c=(method,params={})=>new Promise(r=>{P[++id]=r;ws.send(JSON.stringify({id,method,params}))});
await c('Page.enable');await c('Runtime.enable');await c('Runtime.addBinding',{name:'__aud'});await c('Page.addScriptToEvaluateOnNewDocument',{source:inj});
await c('Browser.grantPermissions',{origin:'https://voice.google.com',permissions:['audioCapture']});console.log('R ready');
const end=async()=>{await rq('/json/close/'+t.id);process.exit(0)};setTimeout(end,20*60e3);
require('readline').createInterface({input:process.stdin}).on('line',async l=>{try{const o=JSON.parse(l);if(o.op==='nav'){await c('Page.navigate',{url:o.url});console.log('R nav')}
else if(o.op==='eval'){const r=await c('Runtime.evaluate',{expression:o.js,returnByValue:true,awaitPromise:true,userGesture:true});console.log('R '+String(r.exceptionDetails?'EXC '+r.exceptionDetails.exception?.description:r.result?.value).replace(/\n/g,' ').slice(0,3000))}
else if(o.op==='quit')await end()}catch(e){console.log('R ERR '+e.message)}})})().catch(e=>{console.log('R ERR '+e.message);process.exit(1)});
