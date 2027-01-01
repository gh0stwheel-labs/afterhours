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
let selectedSeed = 'all'
function rsi(){
  const data=study.population
  const run=data.runs.find(r=>String(r.seed)===selectedSeed)
  const options=data.runs.map(r=>'<option '+(run===r?'selected ':'')+'value="'+r.seed+'">Seed '+r.seed+'</option>').join('')
  const controls='<label class="seed">'+t('View','Выборка')+' <select id="seed"><option value="all">'+t('All 10 seeds','Все 10 запусков')+'</option>'+options+'</select></label>'
  const table=data.runs.map(row=>{
    const fixed=row.correct[20].fixed, rsi=row.correct[20].rsi, d=rsi-fixed
    const width=Math.abs(d)*5
    const bar='<i style="width:'+width+'%;left:'+(d>=0?50:50-width)+'%"></i>'
    return '<tr><th>'+row.seed+'</th><td>'+fixed+'</td><td>'+rsi+'</td><td class="'+(d>0?'rsi':d<0?'fixed':'')+'"><div class="delta">'+bar+'</div>'+(d>0?'+':'')+d+'</td></tr>'
  }).join('')
  const selected=run ? t('Seed ','Запуск ')+run.seed+t(' · 48 English requests',' · 48 запросов на английском') :
    t('10 paired seeds · 20 generations · 48 English requests','10 парных запусков · 20 поколений · 48 запросов на английском')
  const title = run ? t('First-action accuracy','Точность первого действия') :
    t('RSI led by 6.04 percentage points on average','Средняя точность RSI выше на 6,04 п. п.')
  return '<div class="row"><div><h2>'+title+'</h2><p>'+selected+'</p></div>'+controls+'</div>'+
    accuracyChart(run||data,document.documentElement.lang)+
    note(t('Across all ten pairs, RSI won six, tied one and lost three. The exact sign test (p = 0.508) does not establish a consistent advantage.',
      'Во всей серии у RSI шесть побед, одна ничья и три поражения. Точный критерий знаков (p = 0,508) не подтвердил устойчивое преимущество.'))+
    '<details><summary>'+t('Final scores by seed','Итоги по каждому запуску')+'</summary><p>'+t('Correct decisions out of 48 at generation 20','Верные решения из 48 в поколении 20')+
    '</p><table class="pairs"><thead><tr><th>Seed</th><th>Fixed</th><th>RSI</th><th>RSI − Fixed</th></tr></thead><tbody>'+table+'</tbody></table></details>'+
    '<details><summary>'+t('Method and cost','Методика и затраты')+'</summary><p>'+
    t('Both strategies start with the same ten prompts. Fixed rewrites the task prompt. RSI can also rewrite the editor instruction. All seeds reuse the same 48 cases. The sign test excludes the tied pair.',
      'Обе стратегии начинают с десяти одинаковых для каждой пары промптов. Fixed меняет промпт задачи. RSI может менять и инструкцию редактора. Во всех запусках использованы одни и те же 48 задач. Ничья исключена из критерия знаков.')+
    '</p><p>'+t('SD is the sample standard deviation of final accuracy across seeds. Each peak is the highest of five scores. Best-so-far tracks the running maximum for each seed before averaging. Test scores never guide selection.',
      'SD — выборочное стандартное отклонение итоговой точности. Пик — наивысший результат среди пяти измерений. Накопленный максимум считаем отдельно для каждого запуска, затем усредняем. Тестовые оценки не влияют на отбор.')+
    '</p><p>'+t('49,030 local calls · 7,650,059 tokens. RSI used 9.59% more tokens than Fixed after shared initialization.',
      '49 030 локальных вызовов · 7 650 059 токенов. После общей инициализации RSI использовал на 9,59% больше токенов, чем Fixed.')+'</p>'+
    link(repo+'/results/population.json',t('Results for all seeds','Данные всех запусков'))+'</details>'+
    '<details><summary>'+t('Earlier study · 8 cases, 10 seeds','Предыдущая серия · 8 задач, 10 запусков')+'</summary>'+previousStudy()+'</details>'
}
view.onchange = event => {
  if(event.target.id!=='seed')return
  selectedSeed=event.target.value
  const running=Boolean(view.querySelector('.show-best'))
  render()
  if(running)view.querySelector('[data-mode="running"]').click()
  $('#seed').focus({preventScroll:true})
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
  if(!button || button.dataset.mode)return
  if(button.dataset.lang)language=button.dataset.lang
  if(button.dataset.step)index=(index+Number(button.dataset.step)+8)%8
  const selector=button.dataset.lang?'[data-lang="'+language+'"]':'[data-step="'+button.dataset.step+'"]'
  render()
  $(selector).focus({preventScroll:true})
}
$('footer').innerHTML='<span>'+t('Qwen3 4B · Recorded local runs','Qwen3 4B · Записи локальных запусков')+'</span>'+link(repo,t('Method & data','Методика и данные'))
window.addEventListener('hashchange',render)
render()
