'use strict'
const overlay=Boolean(window.PetOverlay)
const preview=!desktop&&!mobile && ['#pet','#perch'].includes(location.hash)
const floating=desktop||overlay||preview
let view=floating?'pet':'home'
const lifeDefaults={mode:'natural',temper:'gentle',kind:'cat',wear:'leaf',room:'garden',roam:true,care:true,
 mood:'calm',diary:[],events:[],last:0,lastCare:0,greeted:0,patCount:0,playCount:0,created:Date.now()}
const labels={mode:'陪伴',wear:'装扮',room:'小屋',kind:'形象',temper:'个性'}
let lastAction=Date.now(),bubbleTimer,menuTimer,playTimer,lastMove=0,wasAway=false,held=false,dragging=false
let nextAction=Date.now()+18000, liveRefresh=false,awayStart=0
const choose=list=>list[Math.floor(Math.random()*list.length)]
const formatTime=n=>new Date(n).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})
const life=()=>state.life
function normalize(s){
 s.life={...lifeDefaults,...s.life}
 s.life.events=s.life.events.slice()
 s.life.diary=s.life.diary.slice()
 return s
}
function dress(){
 const l=life()
 const style=document.body.dataset
 style.kind=l.kind;style.room=l.room;style.wear=l.wear
 for(const id of ['earL','earR'])$(id).firstElementChild.setAttribute('href',l.kind==='bunny'?'#bunEar':'#ear')
 $('pet').setAttribute('aria-label','摸摸'+state.name)
}
function surface(op,value=null){
 if(desktop)return window.pywebview.api.surface(op,value)
 if(overlay)return PetOverlay.surface(op,String(value??''))
}
function popBubble(text){
 if(view!=='pet'||!text)return
 document.body.classList.add('speaking')
 clearTimeout(bubbleTimer)
 bubbleTimer=setTimeout(()=>document.body.classList.remove('speaking'),5400)
}
function active(){
 lastAction=Date.now();nextAction=lastAction+18000
}
function changeView(target){
 if(!floating)return
 if(overlay&&['chat','home','voice','settings'].includes(target)){
   surface('open',target)
   return
 }
 clearTimeout(menuTimer)
 active()
 document.body.classList.remove('speaking')
 if(target!=='home'){
  for(const d of document.querySelectorAll('dialog[open]'))d.close()
 }
 if(target!==view)surface('view',target)
 view=target
 document.body.dataset.view=target
 chat(view==='chat')
 if(view==='menu')menuTimer=setTimeout(()=>changeView('pet'),11000)
 if(view==='home')say('欢迎回家，来看看今天的手记吧。')
 if(view==='chat')setTimeout(()=>$('text').focus(),240)
}
window.changeView=changeView
function menuAction(cmd){
 if(cmd==='quit'){surface('quit');return}
 if(!state||busy)return
 stopMic()
 if(cmd==='settings'){changeView(cmd==='settings'&&overlay?'settings':'home');if(!overlay)$('settings').click();return}
 if(cmd==='mic'){if(overlay)surface('open','voice');else{changeView('pet');$('mic').click()}return}
 if(cmd==='land'){changeView('pet');surface('land');animate('land',650);return}
 if(cmd==='hide'){changeView('pet');surface(cmd);return}
 if(cmd in tips){changeView('pet');action(cmd);return}
 changeView(cmd)
}
const choices=[['chat','聊天','chatIcon'],['feed','喂食','dinner'],['play','玩耍','yarn'],['mic','语音','micro'],
 ['sleep','休息','moon'],['home','小屋','pat'],['settings','设置','gear'],
 ['mini','收纳'],[overlay?'quit':'hide',overlay?'关闭':'托盘'],[overlay?'pet':'land',overlay?'收起':'落到任务栏']]
if(!overlay)choices.push(['quit','退出'])
for(const [id,name,image] of choices){
 const btn=document.createElement('button')
 btn.innerHTML=(image?icon(image):'')+name
 btn.dataset.command=id
 btn.onclick=()=>menuAction(id)
 $('orbit').append(btn)
}
$('quitPet').onclick=()=>surface('quit')
$('exitChat').onclick=()=>changeView('pet')
$('outside').onclick=async()=>{
 if(busy)return
 stopMic()
 if(desktop||preview)changeView(life().mode==='focus'?'mini':'pet')
 else if(mobile){
  const r=await native('float')
  if(r.error)say(r.error)
 }
}
$('outside').append(mobile?'悬浮':'桌面')
$('outside').title=mobile?'开启悬浮伙伴':'回到桌面'
$('outside').setAttribute('aria-label',$('outside').title)
function petTap(){
 if(!state||busy)return
 active();stopMic()
 if(view==='mini'){changeView('pet');animate('stretch',3000);return}
 if(view==='menu'){changeView('pet');return}
 if(view==='chat'){animate('purr');return}
 action('pat')
}
let down,pressTimer,ignoreClick=false
function pointerStart(e){
 if(!floating||e.button!==0||busy||e.target.closest('header button'))return
 if(view==='home'&&!e.currentTarget.matches('header'))return
 down=[e.screenX,e.screenY,e.clientX,e.clientY]
 ignoreClick=false;held=false;dragging=false;active()
 e.currentTarget.setPointerCapture(e.pointerId)
 if(view==='pet')pressTimer=setTimeout(()=>{
  if(!dragging&&down){held=true;ignoreClick=true;changeView('menu')}
 },480)
}
function pointerMove(e){
 if(!down||held)return
 if(!dragging&&Math.hypot(e.screenX-down[0],e.screenY-down[1])>5){
  clearTimeout(pressTimer);dragging=true;ignoreClick=true
  if(view!=='home')animate('drag',90000)
  surface('drag',down.slice(2))
 }
}
function pointerEnd(){
 clearTimeout(pressTimer);down=null;held=false
 if(dragging){surface('release');animate('land',620)}
 dragging=false
}
for(const handle of [$('pet'),document.querySelector('header')]){
 handle.addEventListener('pointerdown',pointerStart)
 handle.addEventListener('pointermove',pointerMove)
 handle.addEventListener('pointerup',pointerEnd)
 handle.addEventListener('pointercancel',pointerEnd)
 handle.addEventListener('lostpointercapture',pointerEnd)
}
$('pet').onclick=()=>{if(!ignoreClick)petTap();ignoreClick=false}
$('pet').oncontextmenu=e=>{if(floating&&view!=='home'){e.preventDefault();changeView('menu')}}
document.addEventListener('keydown',e=>{
 if(desktop&&e.ctrlKey&&e.key.toLowerCase()==='q'){e.preventDefault();surface('quit');return}
 if(e.key==='Escape'&&floating&&!document.querySelector('dialog[open]'))changeView('pet')
})
$('pet').addEventListener('pointerenter',()=>{
 if(state&&view==='pet'&&!busy&&!$('pet').className&&life().mode!=='focus')animate('peek',2000)
})
function journal(l,text,at=Date.now()){
 l.diary.unshift({text,at});l.diary=l.diary.slice(0,80)
}
function follow(l,text,at){
 if(text&&!l.events.some(item=>!item.done&&item.text===text)){
  l.events.unshift({text:text.slice(0,110),at,done:false});l.events=l.events.slice(0,24)
 }
}
function noteTurn(l,op,args){
 const time=Date.now()
 if(op==='action'){
  const a=args.action
  l.mood=({feed:'calm',sleep:'sleepy',pat:'close',play:'excited',dance:'excited'})[a]
  if(a==='pat')l.patCount++
  if(a==='play'||a==='dance')l.playCount++
  const text=({feed:'吃到了小鱼干。',sleep:'在你身边打了个盹。',pat:'被你摸了摸头，呼噜呼噜。',play:'一起追着毛线球跑。',dance:'和你一起跳了一支舞。'})[a]
  if(l.diary[0]?.text!==text||time-l.diary[0].at>3600000)journal(l,text)
 }
 if(op==='chat'){
  const text=args.text.trim()
  l.mood=/难过|好累|失落|压力|烦|紧张|焦虑|不开心/.test(text)?'soft':
    /开心|太好了|成功|通过了|考过了/.test(text)?'excited':'calm'
  if(l.care&&!/别记|不要记|不用记|不需要提醒|别提醒|不用提醒|不要提醒|不用问|不要问|别问/.test(text)){
   const m=text.match(/(明天|后天)(?:上午|下午|晚上|早上)?(?:我)?(?:要|准备|有)?([^。！？，,!?]{2,50})/)
   if(m&&!/[?？]/.test(text)&&!/^的?(天气|几点|星期|周几|几号|下雨|气温)/.test(m[2])){
    const due=new Date()
    due.setDate(due.getDate()+(m[1]==='明天'?1:2))
    due.setHours(text.includes('晚上')?21:text.includes('上午')?13:18,0,0,0)
    follow(l,m[2],due.getTime())
   }
  }
  if(l.mood==='excited')journal(l,'今天有好消息，想把这份开心收好。')
 }
 l.last=time
}
async function saveLife(l,meaningful=true){
 return request('life',{life:l,rev:state.rev,meaningful})
}
function routine(s,now,idle){
 const l=s.life,hour=new Date(now).getHours()
 if(l.mode==='focus')return null
 const awake=l.mode==='lively'
 const canTalk=l.care&&l.mode!=='quiet'&&hour>=8&&hour<23&&now-l.lastCare>(awake?18:80)*60000
 const due=l.events.find(x=>!x.done&&x.at<=now)
 if(idle>=240)return {act:'nap',ms:26000}
 if(canTalk&&due)return {act:'wave',text:'还记得我们的约定吗？点我看看。',due}
 if(canTalk&&now-l.last>45*60000&&now-l.greeted>3*3600000){
  const greeting=l.mood==='soft'?'想说说今天过得怎么样吗？':hour<11?'早安，我刚伸完懒腰！':hour>20?'夜深啦，我在这儿陪着你。':
   s.bond>35?(s.owner||'你')+'，今天也一起晒太阳吧。':'我留了一点阳光给你。'
  return {act:'wave',text:greeting}
 }
 if(hour<6||hour>=23||s.energy<18)return {act:choose(['nap','yawn','rest']),ms:15000}
 const set=l.temper==='curious'?['chase','peek','read','sniff','creep']:l.temper==='cheerful'?['music','jump','turn','tumble','dance']:['read','rest','purr','stretch','wash']
 const preferred=l.patCount>l.playCount?'purr':'play'
 return {act:choose([...set,preferred,'scratch','lick','peek','stretch',...(l.roam&&l.mode!=='quiet'?['walk','walk','run']:[])])}
}
async function live(){
 if(!state||busy||dragging||down||document.hidden||!['home','pet'].includes(view)||recording||
    main.classList.contains('talking')||document.querySelector('dialog[open]'))return
 const now=Date.now(),l=life()
 if(l.mode==='focus')return
 if(now<nextAction&&!wasAway)return
 const idle=desktop?await surface('idle'):(now-lastAction)/1000
 if(busy||dragging||!['home','pet'].includes(view)||document.hidden||document.querySelector('dialog[open]'))return
 if(idle>=240)wasAway=true
 else if(wasAway){
  wasAway=false;active()
  animate('stretch',3000)
  if(l.mode!=='quiet'&&l.care&&now-l.lastCare>3600000&&new Date(now).getHours()>=8&&new Date(now).getHours()<23){
   say(state.bond>35?'你回来啦，刚好醒了！':'我刚睡了个好觉。')
   l.lastCare=now;await saveLife(l,false)
  }
  return
 }
 if(now<nextAction)return
 nextAction=now+1000*({quiet:95,natural:48,lively:22}[l.mode]+Math.random()*19)
 const pick=routine(state,now,idle)
 if(!pick)return
 if(!state.still){
  animate(pick.act,pick.ms||3600)
  if(view==='pet'&&desktop&&['walk','run'].includes(pick.act))surface('walk',choose([-1,1])*(pick.act==='run'?200:105))
 }
 if(pick.text){
  l.greeted=l.lastCare=now
  if(pick.due){
   pick.due.done=true
   journal(l,'你提过「'+pick.due.text+'」，后来怎么样啦？')
  }
  say(pick.text,Boolean(pick.due))
  await saveLife(l,!!pick.due)
 }
}
function readyLife(){
 if(desktop)document.body.classList.add('native')
 document.body.classList.add(desktop||preview?'windows':'phone')
 if(!desktop&&!mobile&&!preview)document.body.classList.remove('phone')
 document.body.dataset.view=view
 if(floating&&life().mode==='focus')changeView('mini')
 if(!life().created)life().created=Date.now()
 const first=!life().last
 if(first&&floating&&view==='pet'&&life().mode!=='quiet'){
   say(overlay?'长按我，打开小菜单。':'右键菜单可退出，拖我换位置。')
 }
 nextAction=Date.now()+(first?19000:6500)
 setInterval(()=>live().catch(console.warn),4000)
}

function memoryLine(parent,text,buttons=[]){
 const line=document.createElement('div');line.className='line'
 const span=document.createElement('span');span.textContent=text;line.append(span)
 for(const [title,fn] of buttons){
  const btn=document.createElement('button');btn.textContent=title;btn.onclick=fn;line.append(btn)
 }
 parent.append(line)
}
function editEntry(title,value,callback,date=0){
 $('editorTitle').textContent=title
 $('fact').value=value;$('fact').maxLength=date?110:500
 $('whenLabel').hidden=!date
 $('when').required=Boolean(date)
 $('when').value=date?new Date(date-new Date(date).getTimezoneOffset()*60000).toISOString().slice(0,16):''
 $('entryForm').onsubmit=e=>{
  e.preventDefault()
  if(!$('fact').value.trim())return
  $('editor').close()
  callback($('fact').value.trim(),new Date($('when').value).getTime())
 }
 $('editor').showModal()
}
function showBook(){
 if(!state)return
 visitPending=false
 const notes=$('notes'),l=life()
 notes.replaceChildren()
 function title(label,link,fn){
  const h=document.createElement('h3')
  h.textContent=label
  if(link){
   const btn=document.createElement('button');btn.textContent=link;btn.onclick=fn;h.append(btn)
  }
  notes.append(h)
 }
 function box(){
  const el=document.createElement('div');el.className='memory';notes.append(el);return el
 }
 function update(fn){
  transact(async()=>{fn();await saveLife(l);showBook()})
 }
 const meta=document.createElement('p')
 meta.className='meta'
 const feel={soft:'想安静陪你',calm:'自在',excited:'雀跃',close:'想贴贴',sleepy:'想打盹'}
 meta.textContent=state.name+' · Lv.'+state.level+'　经验 '+state.experience+'/100　亲密 '+Math.round(state.bond)+'　'+feel[l.mood]
 notes.append(meta)
 const dance=document.createElement('button')
 dance.textContent='一起跳舞';dance.className='primary'
 dance.onclick=()=>{$('growth').close();action('dance')}
 notes.append(dance)
 const gallery=document.createElement('details')
 const summary=document.createElement('summary')
 summary.textContent='动作小剧场'
 gallery.append(summary)
 const poses={wave:'挥爪',read:'读书',chase:'追蝶',music:'听歌',wash:'洗脸',peek:'歪头',jump:'蹦跳',roll:'打滚',tumble:'摇晃',turn:'转身',stretch:'伸懒腰',yawn:'哈欠',nap:'打盹',rest:'趴下',lick:'舔嘴',sniff:'嗅嗅',scratch:'挠耳朵',purr:'呼噜',shy:'害羞',belly:'翻肚皮',hug:'抱心心',sad:'委屈',startled:'吓一跳',celebrate:'庆祝',walk:'散步',run:'快跑',creep:'潜行',think:'思考',talk:'说话',feed:'吃鱼',play:'玩球',pat:'摸头',sleep:'入睡',dance:'跳舞'}
 for(const [id,label] of Object.entries(poses)){
  const btn=document.createElement('button')
  btn.textContent=label
  btn.onclick=()=>{$('growth').close();chat(false);active();animate(id,3800);say(label+'！')}
  gallery.append(btn)
 }
 notes.append(gallery)
 title('我们的小约定','＋ 添加',()=>editEntry('添加约定','',(text,date)=>update(()=>follow(l,text,date)),Date.now()+3600000))
 const events=box()
 if(!l.events.length)memoryLine(events,'试着告诉我“明天要汇报论文”，也可以自己定回访时间。')
 for(const x of l.events){
  memoryLine(events,formatTime(x.at)+' · '+(x.done?'后来怎么样啦？\n':'')+x.text,[
    ['修改',()=>editEntry('修改约定',x.text,(text,at)=>update(()=>Object.assign(x,{text,at,done:false})),x.at)],
    ['删除',()=>update(()=>{l.events=l.events.filter(v=>v!==x);l.diary=l.diary.filter(v=>!v.text.includes('「'+x.text+'」'))})]])
 }
 title('记住的事')
 const facts=box()
 if(!state.memories.length)memoryLine(facts,'对我说“记住我喜欢的颜色是绿色”。')
 function edit(old,text){transact(async()=>{await request('memory',{old,text});showBook()})}
 for(const m of state.memories)memoryLine(facts,m,[
  ['修改',()=>editEntry('修改记忆',m,text=>edit(m,text))],
  ['删除',()=>{if(confirm('从长期记忆删除？聊天记录会保留。'))edit(m,'')}]])
 title('一起度过的日子',l.diary.length?'清空':'',()=>{if(confirm('清空成长日记？'))update(()=>l.diary=[])})
 const diary=box()
 for(const item of l.diary)memoryLine(diary,formatTime(item.at)+'\n'+item.text)
 if(!l.diary.length)memoryLine(diary,'今天就是第一天。')
 if(!$('growth').open)$('growth').showModal()
}
window.visitPending=false
$('profile').onclick=showBook
$('bubble').onclick=()=>{
 if(visitPending){if(overlay){surface('open','book');return}changeView('home');showBook();return}
 if(floating&&view==='pet')changeView('chat')
 else chat(true)
}
$('fold').onclick=()=>view==='chat'?changeView('pet'):chat(false)
function syncedFields(s){
 const data={}
 for(const key of ['name','owner','hunger','energy','happiness','bond','trust','level','experience','life'])data[key]=s[key]
 data.history=s.history.slice(-30)
 data.memories=s.memories.slice(0,80)
 return data
}
async function pairing(op='status'){
 const r=await pywebview.api.pairing(op,$('ipChoice').value)
 if(r.error){$('pairStatus').textContent=r.error;return}
 const list=$('ipChoice')
 list.replaceChildren()
 for(const ip of r.addresses||[r.address])list.add(new Option(ip,ip))
 $('pin').textContent=r.code?r.address+'\n'+r.code.match(/.{1,5}/g).join(' '):''
 $('enablePair').disabled=!list.value
 $('enablePair').textContent=r.code?'关闭接力':'开启一小时接力'
 $('enablePair').onclick=()=>pairing(r.code?'stop':'open')
 $('pairStatus').textContent=list.value?'':'未找到局域网地址，请连接 Wi-Fi。'
}
$('pair').onclick=async()=>{
 $('phonePair').hidden=!mobile
 $('pcPair').hidden=!desktop
 $('pairBox').showModal()
 if(desktop)await pairing()
 else if(!mobile)$('pairStatus').textContent='请在客户端内配对。'
}
let linked=null
async function exchange(direction){
 const host=$('ip').value.trim(),code=$('code').value.replace(/[\s-]/g,'').toUpperCase()
 const status=$('pairStatus')
 if(!host||code.length!==20){status.textContent='请填写电脑地址和 20 位配对码。';return}
 const automatic=direction==='auto'
 if(!automatic&&!confirm('确定使用'+(direction==='push'?'手机进度覆盖电脑':'电脑进度覆盖手机')+'？目标端原有的记录将替换为来源端最近 30 条消息、最多 80 条记忆及成长日记，无法合并。'))return
 if(busy)return
 await transact(async()=>{
  const sendToPC=async request=>{
   const result=await native('relay',{host,code,request})
   if(result.error)throw Error(result.error)
   return result
  }
  try{
   const current=await sendToPC({op:'status'})
   if(direction==='auto'){
    if(!linked||linked.host!==host||linked.code!==code)return
    const pcChanged=current.rev!==linked.pc,phoneChanged=state.rev!==linked.phone
    if(!pcChanged&&!phoneChanged)return
    if(pcChanged&&phoneChanged){
     $('autoPair').checked=false
     status.textContent='两端都有新进度，请手动选择接力方向。';say(status.textContent);return
    }
    direction=pcChanged?'pull':'push'
   }
   if(automatic&&((direction==='push'&&current.extended)||(direction==='pull'&&state.history.length>30))){
    $('autoPair').checked=false
    status.textContent='目标设备有超出接力范围的记录，请手动确认覆盖。';say(status.textContent);return
   }
   let rev
   if(direction==='pull'){
    const result=await sendToPC({op:'pull'})
    rev=result.rev
    const s={...state,...result.pet,last:Date.now(),rev}
    delete s.pending
    const r=await native('write',s)
    if(r.error)throw Error(r.error)
    state=normalize(s);render();showLog()
   }else{
    const r=await sendToPC({op:'push',expected:current.rev,pet:syncedFields(state)})
    if(!r.ok)throw Error('电脑上刚有新进度，请重新选择。')
    rev=r.rev
   }
   linked={host,code,phone:state.rev,pc:rev}
   status.textContent='已接力 · '+formatTime(Date.now())
  }catch(e){status.textContent=e.message;$('autoPair').checked=false}
 })
}
$('pull').onclick=()=>exchange('pull')
$('push').onclick=()=>exchange('push')
if(mobile&&!overlay)setInterval(()=>{
 if(linked&&$('autoPair').checked&&!document.hidden&&!busy&&!document.querySelector('dialog[open]'))exchange('auto')
},60000)
window.gardenResume=async target=>{
 if(!state||busy){setTimeout(()=>window.gardenResume(target),300);return}
 if($('growth').open||$('editor').open||$('prefs').open){
  for(const d of document.querySelectorAll('dialog[open]'))d.close()
 }
 await request('init');showLog()
 if(target==='home')chat(false)
 if(desktop&&life().mode==='focus')changeView('mini')
 if(target==='chat')chat(true)
 if(target==='voice')$('mic').click()
 if(target==='settings')$('settings').click()
 if(target==='book')showBook()
}
window.addEventListener('DOMContentLoaded',()=>{
 if(desktop&&!window.pywebview?.api)window.addEventListener('pywebviewready',start,{once:true})
 else start()
})
