'use strict'
const ru = document.documentElement.lang === 'ru'
const t = (english, russian) => ru ? russian : english
const $ = s => document.querySelector(s)
const repo = 'https://github.com/gh0stwheel-labs/afterhours/tree/main/breeder'
const tabs = {rsi:t('Self-improvement','Самоулучшение'), prompts:t('Prompts','Промпты'), replay:t('Case replay','Примеры')}
const names = {baseline:'Baseline',expert:'Expert Prompt',few_shot:'Few-shot',memory:'Procedural Memory'}
const actions = {
  clarify_purpose:t('Ask about purpose','Уточнить цель'),
  continue_purchase:t('Proceed with purchase','Перейти к покупке'),
  continue_rental:t('Proceed with rental','Перейти к аренде'),
  ask_amount:t('Ask for amount','Уточнить сумму'),
  prepare_draft:t('Prepare a draft','Создать черновик'),
  separate_items:t('Split items','Разделить позиции'),
  explain_limits:t('Explain limitations','Объяснить ограничения'),
  refuse:t('Decline request','Отказать')
}
let language = ru ? 'ru' : 'en'
let index = 0
const view = $('#view')
const link = (url,text) => '<a href="'+url+'">'+text+' ↗</a>'
const pct = (n,total=48) => Number((100*n/total).toFixed(2)).toLocaleString(ru?'ru':'en')+'%'
const note = text => '<div class="note">'+text+'</div>'
const esc = s => s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
function heading(title,desc,show=true) {
  const toggle = '<div class="switch" role="group" aria-label="'+t('Customer messages','Сообщения клиента')+'">'+
    ['en','ru'].map(l=>'<button data-lang="'+l+'" aria-pressed="'+(language===l)+'">'+(l==='en'?t('English','Английский'):t('Russian','Русский'))+'</button>').join('')+'</div>'
  return '<div class="row"><div><h2>'+title+'</h2><p>'+desc+'</p></div>'+(show?toggle:'')+'</div>'
}
function prompts(){
  const scores=study.scores[language].correct
  const max=Math.max(...Object.values(scores).map(x=>x.replication))
  const bars=Object.entries(names).map(([id,name])=>{
    const n=scores[id].replication
    return '<div class="bar '+(n===max?'best':'')+'">'+name+'<i><b style="width:'+n/48*100+'%"></b></i><span>'+n+' / 48</span><strong>'+pct(n)+'</strong></div>'
  }).join('')
  return heading(t('First-action accuracy','Точность первого действия'),t('48 synthetic cases · Choose the customer’s language','48 синтетических задач · Выберите язык клиента'))+
    '<div aria-live="polite">'+bars+'</div>'+
    note(t('Expert Prompt gives Qwen hand-written routing instructions. Few-shot shows 12 labeled examples. All four prompts are in English.',
      'Expert Prompt объясняет модели, как выбрать действие. Эти инструкции написаны вручную. Few-shot показывает 12 размеченных примеров. Все четыре промпта на английском.'))+
    '<details><summary>'+t('How scoring works','Как считали точность')+'</summary><p>'+
    t('Qwen picks one of eight actions. We count exact matches with the reference. These 48 cases cover six actions. Baseline gets only the task and labels. Procedural Memory adds ordered rules. Each strategy stays fixed throughout this test.',
      'Qwen выбирает одно из восьми действий. Учитываются точные совпадения с разметкой. В этих 48 задачах встречаются шесть действий. Baseline получает задачу и список меток. Procedural Memory добавляет упорядоченные правила. Промпты в этом тесте не меняются.')+
    '</p>'+link(repo+'/control.py',t('Read the prompts','Посмотреть промпты'))+'</details>'
}
function replay(){
  const item=study.cases[index]
  return heading(t('One message, four decisions','Одно сообщение, четыре решения'),t('8 separate public cases · Recorded Qwen outputs','8 отдельных открытых задач · Ответы Qwen из журнала'))+
    '<div aria-live="polite"><blockquote>'+esc(item.texts[language])+'</blockquote><div class="target">'+t('Expected action · ','Эталон · ')+actions[item.expected]+'</div>'+
    Object.entries(names).map(([id,name])=>{
      const answer=item.answers[language][id]
      const ok=answer===item.expected
      return '<div class="result"><b>'+name+'</b><span>'+actions[answer]+'</span><b class="'+(ok?'good':'bad')+'">'+(ok?'✓':'×')+'</b></div>'
    }).join('')+'</div><div class="step"><button data-step="-1">'+t('← Previous','← Назад')+'</button><span>'+(index+1)+' / 8</span><button data-step="1">'+t('Next →','Далее →')+'</button></div>'
}
function rsi(){
  const run=study.population
  const points=Object.entries(run.correct)
  const end=points.at(-1)[1]
  const difference=end.rsi-end.fixed
  const gap=pct(difference,run.cases).replace('%','')
  const pos=n=>100-100*n/run.cases
  const chart=['fixed','rsi'].map(arm=>{
    const values=points.map(([g,p])=>p[arm])
    const path=values.map((n,i)=>25*i+','+pos(n)).join(' ')
    const markers=values.map((n,i)=>'<i style="left:'+25*i+'%;top:'+pos(n)+'%"></i>').join('')
    return '<div class="line '+arm+'"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><polyline points="'+path+'" vector-effect="non-scaling-stroke"/></svg>'+markers+'</div>'
  }).join('')
  const grid=[0,25,50,75,100].map(n=>'<div class="gridline" style="top:'+(100-n)+'%"><span>'+n+'%</span></div>').join('')
  const ticks=points.map(([g],i)=>'<span class="tick" style="left:'+25*i+'%">'+g+'</span>').join('')
  const legend=['rsi','fixed'].map(arm=>'<span class="'+arm+'">'+(arm==='rsi'?'RSI':'Fixed')+' <b>'+pct(end[arm])+'</b> · '+end[arm]+'/48</span>').join('')
  const rows=points.map(([g,p])=>'<tr><th scope="row">'+g+'</th><td>'+p.fixed+'/48 · '+pct(p.fixed)+'</td><td>'+p.rsi+'/48 · '+pct(p.rsi)+'</td></tr>').join('')
  return heading(t('RSI got '+difference+' more decisions right than Fixed','RSI выбрал верное действие на '+difference+' раз чаще, чем Fixed'),
    t('Preliminary · Seed 1000 only · 48 English requests','Предварительно · Только seed 1000 · 48 запросов на английском'),false)+
    '<div class="legend">'+legend+'</div><div class="plot" aria-hidden="true">'+grid+chart+ticks+'</div>'+
    '<div class="caption">'+t('Generation','Поколение')+'</div>'+
    note(t('RSI trailed Fixed at generations 5, 10 and 15. At generation 20, it led by '+gap+' percentage points. This is the first of 10 planned paired runs.',
      'В поколениях 5, 10 и 15 RSI уступал Fixed. К поколению 20 он вышел вперёд на '+gap+' п. п. Здесь показан первый из 10 запланированных парных запусков.'))+
    '<details><summary>'+t('Scores and method','Результаты и методика')+'</summary><p>'+
    t('Both strategies start with the same ten prompts. Fixed rewrites the task prompt. RSI can also rewrite the editor instruction. Generation zero is the best initial candidate. The test uses the same 48 English cases as the prompt comparison.',
      'Обе стратегии начинают с одних и тех же десяти промптов. Fixed меняет промпт задачи. RSI может менять и инструкцию редактора. Нулевая точка — лучший исходный кандидат. Для оценки использованы те же 48 английских запросов, что и в сравнении промптов.')+
    '</p><table><thead><tr><th>'+t('Generation','Поколение')+'</th><th>Fixed</th><th>RSI</th></tr></thead><tbody>'+rows+'</tbody></table>'+
    link(repo+'/results/population-1000.json',t('Seed 1000 data','Данные seed 1000'))+'</details>'+
    '<details><summary>'+t('Earlier study · 8 cases, 10 seeds','Предыдущая серия · 8 задач, 10 запусков')+'</summary>'+previousStudy()+'</details>'
}
function previousStudy(){
  const x=i=>84+69*i, y=v=>218-4*(v-20)
  const axis=[20,30,40,50,60].map(p=>'<text x="0" y="'+(y(p)+5)+'">'+p+'%</text><path d="M84 '+y(p)+'H912" stroke="#d4dfdf"/>').join('')
  const curves=Object.entries(study.curve).map(([arm,values])=>{
    const color=arm==='fixed'?'#ae5524':'#007465'
    return '<polyline points="'+values.map((v,i)=>x(i)+','+y(v)).join(' ')+'" stroke="'+color+'" stroke-width="3" fill="none"/>'+
    values.map((v,i)=>'<circle cx="'+x(i)+'" cy="'+y(v)+'" r="'+(arm==='fixed'?6:4)+'" fill="'+color+'"><title>'+arm+' · '+i+' · '+v+'%</title></circle>').join('')
  }).join('')
  const labels=study.curve.fixed.map((_,i)=>'<text x="'+x(i)+'" y="245" text-anchor="middle">'+i+'</text>').join('')
  return heading(t('Both strategies finished at 46.25%','Обе стратегии закончили на 46,25%'),t('10 paired seeds · 12 generations · 8 public cases per seed','10 парных запусков · 12 поколений · 8 открытых задач на запуск'),false)+
    '<div class="scroll"><svg class="graph" viewBox="-12 -14 980 290" preserveAspectRatio="none" role="img" aria-label="'+t('Mean accuracy by generation','Средняя точность по поколениям')+'" fill="#334c58"><text x="64" y="20" fill="#ae5524">● Fixed</text><text x="165" y="20" fill="#007465">● RSI</text><text x="904" text-anchor="end" y="20">'+t('Generation','Поколение')+' →</text>'+axis+'<path d="M84 98H912" stroke="#617a9e" stroke-dasharray="5 5"/>'+labels+curves+'</svg></div>'+
    note(t('Fixed edits the task prompt. RSI can also edit the instruction used to make those edits. RSI won four pairs, tied two and lost four. Both finished below the original 50% baseline.',
    'Fixed меняет промпт задачи. RSI может менять и инструкцию, по которой редактирует этот промпт. У RSI четыре победы, две ничьи и четыре поражения. Обе стратегии уступили исходным 50%.'))+
    '<p>'+link(repo+'/results/series-01.json',t('Per-seed data','Данные по запускам'))+'</p>'
}
function render(){
  const hash=location.hash.slice(1)
  const page=Object.hasOwn(tabs,hash)?hash:hash.startsWith('benchmark')?'rsi':hash.startsWith('replay')?'replay':'rsi'
  $('.tabs').innerHTML=Object.entries(tabs).map(([id,name])=>'<a href="#'+id+'" '+(page===id?'aria-current="page"':'')+'>'+name+'</a>').join('')
  $('.lang').href=(ru?'index.html':'ru.html')+'#'+page
  view.innerHTML=({prompts,replay,rsi})[page]()
}
view.onclick=event=>{
  const button=event.target.closest('button')
  if(!button)return
  if(button.dataset.lang)language=button.dataset.lang
  if(button.dataset.step)index=(index+Number(button.dataset.step)+8)%8
  const selector=button.dataset.lang?'[data-lang="'+language+'"]':'[data-step="'+button.dataset.step+'"]'
  render()
  $(selector).focus({preventScroll:true})
}
$('footer').innerHTML='<span>'+t('Qwen3 4B · Recorded local runs','Qwen3 4B · Записи локальных запусков')+'</span>'+link(repo,t('Method & data','Методика и данные'))
window.addEventListener('hashchange',render)
render()
