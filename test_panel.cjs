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
