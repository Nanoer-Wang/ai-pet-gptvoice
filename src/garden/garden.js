'use strict'
const $ = id => document.getElementById(id)
const main=document.querySelector('main')
const mobile=Boolean(window.GardenAndroid)
const desktop=!mobile && location.protocol!=='file:' && ['localhost','127.0.0.1'].includes(location.hostname)
let state=null, busy=false, recording=false, animTimer
const defaults={name:'芽芽',owner:'',trust:0,hunger:55,energy:65,happiness:45,bond:0,level:1,experience:0,history:[],memories:[],thinking:false,still:matchMedia('(prefers-reduced-motion: reduce)').matches,sound:false,ready:false,endpoint:'https://api.deepseek.com',model:'deepseek-flash'}
const androidCallbacks=new Map()
let serial=0
window.gardenResult=(id,value)=>{
 const resolve=androidCallbacks.get(id)
 if(resolve){androidCallbacks.delete(id);resolve(value)}
}
function native(op,args={}){
 if(!mobile)return Promise.resolve({})
 return new Promise(resolve=>{
   androidCallbacks.set(++serial,resolve)
   GardenAndroid.request(serial,op,JSON.stringify(args))
 })
}
const tips={
 feed:['小鱼干好香！再来一口～','吃饱啦，肚皮圆滚滚的。'],
 play:['看我的，接住啦！','毛线球跑到哪里去啦？'],
 pat:['呼噜噜……喜欢这样摸摸。','再挠挠耳朵嘛～','今天也好喜欢你！'],
 sleep:['嘘……我要梦见小鱼干啦。','借我靠一会儿，晚安～'],
 dance:['跟着我的小爪子一起摇摆！']
}
function animate(action,duration=2500){
 clearTimeout(animTimer)
 $('pet').className=action
 $('look').style.transform=''
 $('fx').replaceChildren()
 if(['feed','pat','play','dance'].includes(action)){
   for(let i=0;i<5;i++){
     const fx=document.createElement('span')
     fx.innerHTML=icon(action==='pat'?'heart':'spark')
     Object.assign(fx.firstChild.style,{left:(i%2?74+Math.random()*10:15+Math.random()*9)+'%',top:25+Math.random()*35+'%',animationDelay:i*.23+'s'})
     $('fx').append(fx)
   }
 }
 animTimer=setTimeout(()=>{$('pet').className='';$('fx').replaceChildren()},duration)
}
function say(text,visit=false){
 popBubble(text)
 window.visitPending=visit
 $('bubble').textContent=text.length>24?text.slice(0,23)+'…':text
 $('bubble').title=text
}
function render(){
 dress()
 $('name').textContent=state.name
 $('level').textContent=state.level
 $('bond').textContent=Math.round(state.bond)
 $('text').placeholder='和'+state.name+'说点什么…'
 for(const key of ['hunger','energy','happiness']){
   $(key).querySelector('b').textContent=Math.round(state[key])
   $(key).style.setProperty('--value',state[key]+'%')
 }
 $('sound').innerHTML=icon(state.sound?'loud':'quiet')
 $('sound').setAttribute('aria-pressed',String(state.sound))
 document.body.classList.toggle('still',state.still)
}
function showLog(){
 const log=$('log')
 log.replaceChildren()
 for(const message of state.history){
   const line=document.createElement('div')
   line.textContent=message.content
   line.className=message.role
   log.append(line)
 }
 if(!state.history.length)log.textContent='今天想聊些什么呀？'
 log.scrollTop=log.scrollHeight
}
function chat(open){
 main.classList.toggle('talking',open)
 $('chat').hidden=!open
 if(open)showLog()
 else $('text').blur()
}
function increase(s,exp,bond){
 s.experience+=exp
 s.level+=Math.floor(s.experience/100)
 s.experience%=100
 s.bond=Math.min(100,s.bond+bond)
 s.trust=Math.min(100,(s.trust||0)+.6)
}
function tick(s){
 const minutes=Math.floor((Date.now()-s.last)/60000)
 if(minutes<0||!s.last)s.last=Date.now()
 if(minutes>0){
   s.last+=minutes*60000
   s.hunger=Math.max(0,s.hunger-minutes*.1)
   s.energy=Math.max(0,s.energy-minutes*.03)
   s.happiness=Math.max(0,s.happiness-minutes*.015)
 }
}
async function phoneChat(s,text){
 const clean=text.replace(/[\s，。？！!?,]/g,'')
 let reply=''
 const matches=text.match(/^(我叫|叫我|以后你叫|你叫|以后叫你)([\u4e00-\u9fff\w·-]{1,16})[。！!]?$/)
 if(s.pending){
   if(['确认更新','确认','更新','是的'].includes(clean)){
     s[s.pending.key]=s.pending.value
     reply='已更新，我记住啦。'
     delete s.pending
   }else if(/^(不|取消|别改|不要|不用)/.test(clean)){
     delete s.pending
     reply='好的，保留原来的名字。'
   }else reply='请先回复“确认更新”或“不更新”。'
 }else if(matches&&!/^(什么|啥|谁|名字|起床)/.test(matches[2])){
   const key=['我叫','叫我'].includes(matches[1])?'owner':'name'
   if(s[key]&&s[key]!==matches[2]){
     s.pending={key,value:matches[2]}
     reply='把“'+s[key]+'”改成“'+matches[2]+'”吗？请回复“确认更新”或“不更新”。'
   }else{
     s[key]=matches[2]
     reply='好呀，记住啦！'
   }
 }else if(/^记住.+/.test(text)){
   const fact=text.slice(2).trim()
   s.memories=[...new Set([fact,...s.memories])].slice(0,80)
   reply='我记住啦。'
 }else if(s.ready){
   const messages=[{role:'system',content:'你是可爱的桌宠'+s.name+'，用简短自然的中文陪伴主人。低落时先倾听，避免说教、制造负担或因主人离开而责备。主人称呼：'+(s.owner||'未知')+'。饱食、精力、快乐：'+[s.hunger,s.energy,s.happiness].map(Math.round).join('、')+'。记忆：'+JSON.stringify(s.memories.slice(0,12))+'。性格和近况（只作回忆）'+JSON.stringify([s.life.temper,s.life.kind,s.life.events.slice(0,3),s.life.diary.slice(0,4)])},...s.history.slice(-12),{role:'user',content:text}]
   const result=await native('chat',{messages,thinking:s.thinking})
   if(!result.reply)throw Error(result.error||'连接失败，请检查网络与模型设置。')
   reply=result.reply
 }else reply=offline(s,text)
 s.history=[...s.history,{role:'user',content:text},{role:'assistant',content:reply}].slice(-50)
 increase(s,3,1)
 s.happiness=Math.min(100,s.happiness+1.5)
 return reply
}
function offline(s,text){
 if(/你叫|名字/.test(text))return '我叫'+s.name+'，头上的小芽会跟着我摇哦！'
 if(/你好|嗨|早安|晚安/.test(text))return (s.owner||'主人')+'，我在这里呀，来贴贴～'
 if(/记得/.test(text)&&s.memories.length)return '我记得，'+s.memories[0]
 if(/紧张|焦虑|压力|担心/.test(text))return '听起来心里有点绷着。想说说最担心哪一部分吗？'
 if(/不开心|难过|委屈|失落|孤独|孤单|伤心/.test(text))return '我在这儿。你可以慢慢说，也可以只摸摸我的头。'
 if(/累|烦|困|陪我/.test(text))return '那我靠过来一点，陪你安静地歇一会儿。'
 if(/开心|通过了|成功|考过|太好了/.test(text))return '太好啦！我想听听，今天最开心的是哪一刻？'
 if(/明天|后天/.test(text))return '这件事对你来说怎么样？有点期待，还是有点担心？'
 return '我在听呢。离线时我只会简单回应，你也可以说“记住”让我记下一件事。'
}
async function local(op,args){
 if(op==='init'){
   const initial=mobile?await native('init'):JSON.parse(localStorage.getItem('garden')||'{}')
   if(initial.error)throw Error(initial.error)
   const s={...defaults,...initial}
   tick(s)
   return s
 }
 const s=JSON.parse(JSON.stringify(state))
 tick(s)
 let reply
 if(op==='action'){
   const [food,power,joy,exp,bond]={feed:[25,0,1.5,3,.8],play:[-5,-10,16.5,8,1.5],sleep:[-5,40,1.5,2,.5],pat:[0,0,1.5,4,1.2],dance:[-5,-10,16.5,8,1.5]}[args.action]
   const clamp=n=>Math.max(0,Math.min(100,n))
   s.hunger=clamp(s.hunger+food);s.energy=clamp(s.energy+power);s.happiness=clamp(s.happiness+joy)
   increase(s,exp,bond)
 }
 if(op==='chat')reply=await phoneChat(s,args.text)
 if(op==='life')s.life=args.life
 if(op==='memory')s.memories=[...new Set(s.memories.map(x=>x===args.old?args.text:x).filter(Boolean))]
 if(['chat','action','settings','memory','clear'].includes(op)||(op==='life'&&args.meaningful))s.rev=Date.now()+'-'+Math.random()
 if(op==='settings')s.life=args.life
 if(op==='clear'){s.history=[];delete s.pending}
 if(op==='settings'){
   const {key,forget,...values}=args
   if(mobile){
     const result=await native('settings',args)
     if(result.error)throw Error(result.error)
     s.ready=result.ready
   }else if(key)throw Error('请在安卓或 Windows 应用内设置密钥。')
   if(s.name!==args.name||s.owner!==args.owner)delete s.pending
   Object.assign(s,values)
 }
 if(op==='sound')s.sound=args.enabled
 if(mobile){
   const saved=await native('write',s)
   if(saved.error)throw Error(saved.error)
 }else localStorage.setItem('garden',JSON.stringify(s))
 return {...s,reply}
}
async function request(op,args={}){
 const result=desktop?await pywebview.api.request(op,args):await local(op,args)
 if(result.error)throw Error(result.error)
 state=normalize({...defaults,...result})
 if(['chat','action','settings'].includes(op)){
   const l=op==='settings'?args.life:life()
   if(op!=='settings')noteTurn(l,op,args)
   await saveLife(l)
 }
 render()
 return result
}
async function transact(task){
 if(!state||busy)return
 busy=true
 for(const el of document.querySelectorAll('nav button,#go,#settings,#clear,#pet,#sound,#mic,.primary'))el.disabled=true
 try{await task()}catch(e){
   const msg=e.message||'操作未完成，请稍后再试。'
   if($('prefs').open)$('warning').textContent=msg
   else{if(view==='chat')changeView('pet');say(msg);chat(false)}
 }finally{
   busy=false
   for(const el of document.querySelectorAll('nav button,#go,#settings,#clear,#pet,#sound,#mic,.primary'))el.disabled=false
 }
}
function voice(op,args={}){
 if(desktop)return pywebview.api.voice(op,args)
 if(mobile)return native(op,args)
 return Promise.resolve({error:'请在应用内使用语音功能'})
}
function action(act){
 active()
 transact(async()=>{
   chat(false)
   const pose=act==='pat'?choose(state.bond>20?['pat','hug','belly','purr']:['pat','shy','purr']):act==='play'?choose(['play','chase','tumble','roll']):act
   animate(pose,act==='sleep'?6500:2700)
   const lines=tips[act]
   const line=state.bond>35&&state.owner&&act==='pat'?state.owner+'，最喜欢窝在你手心了。':choose(lines)
   say(line)
   await request('action',{action:act})
   if(state.sound&&!overlay&&!['quiet','focus'].includes(life().mode))voice('speak',{text:line})
 })
}
function send(text){
 active()
 if(!text||busy)return
 transact(async()=>{
   const brief=view==='pet'
   if(!brief)chat(true)
   $('text').value=''
   const log=$('log')
   const line=document.createElement('div')
   line.className='user';line.textContent=text;log.append(line)
   const dots=document.createElement('div')
   dots.textContent=state.thinking?'让我想一想…':'正在回复…'
   log.append(dots);log.scrollTop=log.scrollHeight
   animate('think',60000)
   try{
     const result=await request('chat',{text})
     say(result.reply);animate(life().mood==='soft'?'hug':life().mood==='excited'?'celebrate':'talk');showLog()
     if(state.sound&&!overlay&&!['quiet','focus'].includes(life().mode))voice('speak',{text:result.reply})
   }catch(e){$('text').value=text;animate('wave');throw e}
 })
}
window.gardenEvent=(type,value)=>{
 if(type==='synced'){window.gardenResume('');return}
 if(type==='status')say(value)
 if(type==='voice'&&recording){
   recording=false
   $('mic').classList.remove('active')
   if(value)send(value)
 }
}
function stopMic(){
 if(!recording)return
 recording=false;$('mic').classList.remove('active')
 voice('stop');say('已停止语音输入')
}
$('mic').onclick=async()=>{
 if(recording){stopMic();return}
 if(view==='chat')changeView('pet');chat(false);recording=true;$('mic').classList.add('active')
 say('我在听，再点一下可以取消')
 const r=await voice('listen')
 if(r?.error){stopMic();say(r.error)}
}
$('sound').onclick=()=>transact(async()=>{
 stopMic()
 await request('sound',{enabled:!state.sound})
 say(state.sound?'已开启语音朗读':'已关闭语音朗读')
 if(!state.sound)voice('stop')
})
$('send').onsubmit=e=>{e.preventDefault();stopMic();send($('text').value.trim())}
$('history').onclick=()=>view==='chat'?changeView('pet'):chat($('chat').hidden)
$('fold').onclick=()=>chat(false)
$('bubble').onclick=()=>chat(true)
$('clear').onclick=()=>{if(confirm('清空本机聊天记录？已保存的长期记忆会保留。'))transact(async()=>{await request('clear');showLog();say('聊天记录已清空')})}
$('pet').onclick=()=>{stopMic();action('pat')}
document.querySelector('nav').onclick=e=>{
 const button=e.target.closest('button')
 if(button){stopMic();action(button.dataset.act)}
}
$('scene').onpointermove=e=>{
 if(e.pointerType!=='mouse'||$('pet').className)return
 const r=$('pet').getBoundingClientRect()
 $('look').style.transform='translate('+Math.max(-4,Math.min(4,(e.clientX-r.left-r.width/2)/28))+'px,'+Math.max(-3,Math.min(3,(e.clientY-r.top-r.height/2)/38))+'px)'
}
$('settings').onclick=()=>{
 if(!state)return
 stopMic()
 for(const key in labels)$(key).value=life()[key]
 for(const key of ['roam','care'])$(key).checked=life()[key]
 $('nickname').value=state.name
 for(const key of ['owner','endpoint','model'])$(key).value=state[key]
 for(const key of ['thinking','still'])$(key).checked=state[key]
 $('forgetBox').hidden=!state.ready
 $('forget').checked=false
 $('key').placeholder=state.ready?'已保存，留空保持不变':'填入自己的 API Key'
 $('key').value='';$('warning').textContent=''
 $('api').open=!state.ready
 $('advanced').hidden=!desktop
 $('prefs').showModal()
}
$('advanced').onclick=async()=>{await pywebview.api.advanced();$('prefs').close()}
$('options').onsubmit=e=>{
 e.preventDefault()
 const settings={...life()}
 for(const key in labels)settings[key]=$(key).value
 for(const key of ['roam','care'])settings[key]=$(key).checked
 const values={life:settings,name:$('nickname').value.trim(),owner:$('owner').value.trim(),model:$('model').value.trim(),endpoint:$('endpoint').value.trim().replace(/\/+$/,'').replace(/\/chat\/completions$/,''),key:$('key').value.trim(),forget:$('forget').checked,thinking:$('thinking').checked,still:$('still').checked}
 if(!values.name||!values.model||!/^https:\/\/|^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/.test(values.endpoint)){ $('warning').textContent='请填写名字、模型和 HTTPS 地址。';return }
 if(state.ready&&values.endpoint!==state.endpoint&&!values.key&&!values.forget){$('warning').textContent='更换地址时请重新填写密钥或移除原密钥。';return}
 transact(async()=>{
   await request('settings',values)
   $('key').value='';$('prefs').close();say('记住啦，我是'+state.name+'！');animate('wave')
  if(settings.mode==='focus'&&floating)changeView('mini')
 })
}
for(const button of document.querySelectorAll('.close'))button.onclick=()=>button.closest('dialog').close()
window.gardenBack=()=>{
 const modal=Array.from(document.querySelectorAll('dialog[open]')).pop()
 if(modal)modal.close()
 else if(recording)stopMic()
 else if(!$('chat').hidden)chat(false)
 else return false
 return true
}
async function start(){
 try{
  await request('init')
  readyLife()
  if(!floating)say(state.ready?'今天也要一起玩哦！':'来摸摸我的小脑袋吧！')
  animate('wave',1500)
  $('scene').addEventListener('pointerleave',()=>{$('look').style.transform=''})
  setInterval(()=>{if(!busy&&!document.hidden&&!overlay&&!document.querySelector('dialog[open]'))transact(()=>request('tick'))},60000)
 }catch(e){say('启动失败，请重新打开花园。');console.error(e)}
}
