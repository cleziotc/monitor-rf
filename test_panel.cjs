// Exercita lógica e eventos de formulário em um DOM mínimo, sem browser.
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm')
const html=fs.readFileSync('painel.html','utf8')
class Element {
 constructor(){this.style={};this.value='';this.textContent='';this.dataset={};this.children=[]}
 set innerHTML(h){this.html=h;for(const m of h.matchAll(/id="([^"]+)"/g))elements[m[1]]=new Element()}
 reportValidity(){return +this.value>=1&&+this.value<=300}
 replaceChildren(){this.children=[]}
 append(e){this.children.push(e)}
 scrollIntoView(){}
}
const elements={}
const document={documentElement:{dataset:{api:'off'}},getElementById:id=>elements[id],createElement:()=>new Element()}
new Element().innerHTML=html.split('<script>')[0]
let saved,frame
const context={document,localStorage:{setItem:(key,val)=>saved=val,getItem:()=>null},setInterval:fn=>frame=fn}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],context)
const e=elements
assert.equal(Object.keys(e).filter(k=>k.endsWith('limit')).length,8)
assert.equal(Object.keys(e).filter(k=>k.endsWith('time')).length,8)
e.scene0.value='silence'
for(let i=0;i<39;i++)frame()
assert.equal(e.state0.textContent,'Em contagem')
frame()
assert.equal(e.state0.textContent,'Alerta')
assert.equal(e.state1.textContent,'Normal')
assert.match(e.feed.children[0].textContent,/silêncio/)
e.scene0.value='ok'
for(let i=0;i<8;i++)frame()
assert.equal(e.state0.textContent,'Normal')
e['1audiotime'].value='1'; e['1audiotime'].oninput()
e['1audiolimit'].value='-38'; e['1audiolimit'].oninput()
e.save.onclick().then(()=>{
 assert.equal(JSON.parse(saved)[1].limits.audio,-38)
 assert.equal(JSON.parse(saved)[0].limits.audio,-35)
 e.scene1.value='low'
 for(let i=0;i<4;i++)frame()
 assert.equal(e.state1.textContent,'Alerta')
 e.status.onclick()
 assert.match(e.feed.children[0].textContent,/Jovem Pan/)
 e.scene1.value='usb';frame()
 assert.equal(e.state1.textContent,'Falha no SDR')
 console.log('Painel OK · DOM simulado')
})

async function thermalTest(){
 const t=Date.UTC(2026,11,22,4,0)/1000
 const cpu={id:'cpu',label:'CPU',current:70400,peak:73000,at:t-10,trips:{passive:85000,hot:95000}}
 const ddr={id:'ddr',label:'DDR',current:null,peak:null,at:null,trips:{}}
 const summary={ts:t,saved:true,sensors:[cpu,ddr]}
 const rows={cpu:[[t-7200,61500,63000,t-7200],[t-60,69000,73000,t-10],[t,70400,70400,t]],ddr:[]}
 let blob,clicked
 Object.assign(context,{fetch:async()=>({ok:true,json:async()=>rows}),AbortSignal,Blob,
  URL:{createObjectURL:b=>{blob=b;return 'blob:test'}},setTimeout:()=>{}})
 Element.prototype.click=function(){clicked=this.download}
 e.windowHours.value='24'
 context.temperatures(summary)
 await new Promise(resolve=>setImmediate(resolve))
 assert.match(e.temps.html,/70,4 °C/)
 assert.match(e.temps.html,/73,0 °C às 00:59/)
 assert.match(e.temps.html,/Sem leitura/)
 assert.match(e.plots.html,/3\/1440 min/)
 assert.match(e.plots.html,/sem amostras/)
 e.windowHours.value='1'
 e.windowHours.onchange()
 assert.match(e.plots.html,/2\/60 min/)
 assert.doesNotMatch(e.plots.html,/61,5 °C/)
 e.exportHeat.onclick()
 assert.equal(clicked,'sentinela-temperaturas.csv')
 assert.match(await blob.text(),/61,500;63,000/)
 assert.match(context.sensorCard({...cpu,current:85000}),/Limite passivo atingido/)
 assert.match(context.sensorCard({...cpu,current:95000}),/sensor danger/)
 context.temperatures(null)
 assert.match(e.temps.html,/indisponível/)
 assert.equal(e.exportHeat.disabled,true)
 console.log('Temperaturas OK · máximo, horário, gráfico, falhas e CSV')
}
thermalTest().catch(err=>{console.error(err);process.exitCode=1})

async function adminTest(path){
 const template=fs.readFileSync('admin.html','utf8')
 const registry={}, calls=[]
 class Node {
  constructor(){this.children=[];this.textContent=''}
  set innerHTML(t){this.html=t;for(const m of t.matchAll(/id="([^"]+)"/g))registry[m[1]]=new Node()}
  setAttribute(k,v){this[k]=v}
  add(e){this.append(e)}
  append(e){this.children.push(e)}
  get childElementCount(){return this.children.length}
 }
 new Node().innerHTML=template.split('<script>')[0]
 const doc={getElementById:id=>registry[id],createElement:()=>new Node()}
 const rows=JSON.parse(fs.readFileSync('presets.json')).map(r=>({...r,agc:false,ppm:0,window:1}))
 rows[0].name='<img src=x>'
 const state={rows,box:{ready:true,version:'0.3.0-alpha.3'},channels:[{m:{rf:-24,rds:-38,rds_raw:-120,rds_floor:-55,clip:0},at:'agora'},{error:'USB'}]}
 const bot={enabled:true,owner:'123',chat:'123',configured:true}
 const u={version:state.box.version,latest:'v0.3.0',previous:'0.3.0-alpha.2',notes:'<img src=x>',available:true,history:[{ts:10,message:'OK',version:'X'}]}
 const replies={'/state':state,'/settings':{rows,gains:[14.4,16.6],windows:[.25,1],bot},'/receivers':{retuned:[1]},'/telegram':bot,'/updates':u}
 const ctx={location:{pathname:path},document:doc,AbortSignal,window:{addEventListener(){}},Option:class{},
  setTimeout(){},clearTimeout(){},confirm:()=>true,fetch:async(url,opts)=>{
   if(opts.body){assert.equal(opts.headers['X-FM-Panel'],'1');calls.push([url,JSON.parse(opts.body)])}
   return {ok:true,json:async()=>structuredClone(replies[url]||{})}
  }}
 await vm.runInNewContext(template.split('<script>')[1].split('</script>')[0],ctx)
 const ui=registry
 assert.equal(ui.fatal.textContent,'')
 if(path==='/configuracoes'){
  assert(!ui.receivers.html.includes('<img'))
  assert.equal(ui.station0.textContent,rows[0].name)
  assert.match(ui.raw0.textContent,/75/);assert.match(ui.avg0.textContent,/38/)
  ui.agc0.checked=true;ui.agc0.onchange()
  assert(ui.gain0.disabled)
  ui.mhz0.value='88,75';ui.ppm0.value='-3'
  await ui.radioForm.onsubmit({preventDefault(){}})
  assert.equal(calls[0][1][0].mhz,88.75)
  assert.equal(calls[0][1][0].agc,true)
  assert.equal(calls[0][1][1].agc,false)
  ui.token.value='sample'
  await ui.botForm.onsubmit({preventDefault(){}})
  assert.equal(calls[1][0],'/telegram');assert.equal(ui.token.value,'')
  await ui.testBot.onclick();assert.equal(calls[2][0],'/telegram/test')
 }else{
  assert.equal(ui.notes.textContent,u.notes);assert.equal(ui.history.children.length,1)
  assert.equal(ui.install.disabled,false);assert.equal(ui.rollback.disabled,false)
  await ui.install.onclick();assert.equal(calls[0][0],'/update/install')
  ctx.updates({...u,version:'0.3.0',available:false},state)
  assert.equal(ui.phase.textContent,'Atualizado');assert(ui.install.disabled)
  ctx.updates({...u,latest:null,available:false,message:'GitHub HTTP 404.'},state)
  assert.match(ui.operation.textContent,/404/);assert.match(ui.github.textContent,/dispensam token/)
  ctx.updates({...u,busy:true},state)
  assert(ui.install.disabled&&ui.check.disabled&&ui.rollback.disabled)
 }
 console.log('Administração OK · DOM simulado · '+path)
}
adminTest('/configuracoes').then(()=>adminTest('/atualizacoes'))
require('./test_display.cjs')
