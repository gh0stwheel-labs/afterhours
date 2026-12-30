const rus=document.documentElement.lang==='ru'
const t=(en,ru)=>rus?ru:en
const $=s=>document.querySelector(s)
const main=$('main')
const repo='https://github.com/gh0stwheel-labs/afterhours/blob/main/'
const replay=t('Replay','Разбор'), bench=t('Benchmarks','Сравнение')
$('#replay').textContent=replay
$('#benchmark').textContent=bench
$('.logo').href=rus?'ru.html':'index.html'
$(rus?'#ru':'#en').setAttribute('aria-current','page')
$('footer span').textContent=t('Scripted examples only. No message leaves your browser.','Сценарии заданы заранее. Сообщения остаются в браузере.')
$('footer a').textContent=t('Research protocol ↗','Протокол исследования ↗')
const question=t('Is this a rental deposit or a reservation for a purchase?','Вы вносите залог за аренду или бронируете квартиру для покупки?')
const purchase=t('For a purchase reservation, check the amount with the developer.','Для бронирования при покупке уточните сумму у застройщика.')
const narrow=t('Ask what the deposit is for only when the customer hasn’t already told us.','Уточняй назначение депозита, только если клиент ещё не назвал вид сделки.')
const cases=[
 {title:t('An ambiguous deposit','Неоднозначный депозит'),id:'E01',
 msg:t('I need to put down a deposit on an apartment in Phuket.','Мне нужно внести депозит за квартиру на Пхукете.'),
 a:t('For a rental, check the deposit amount in your lease.','Для аренды уточните сумму залога по договору.'),b:question,
 note:t('The customer later mentioned a purchase. On replay, the agent sees only the opening message and asks first.','Позже клиент сообщил о покупке. При повторе агент видит только первую реплику и сначала уточняет цель.'),
 rule:narrow,decision:t('Mistake fixed','Ошибка исправлена'),pass:[false,true]},
 {title:t('A known purchase','Покупка уже подтверждена'),id:'R01',
 msg:t('I’m buying an apartment and want to pay a reservation deposit.','Покупаю квартиру, хочу внести депозит за бронь.'),
 a:purchase,b:purchase,rule:narrow,pass:[true,true],decision:t('Still correct','Без регрессии'),
 note:t('The customer already specified a purchase. The narrow rule leaves a correct reply intact.','Клиент сразу назвал цель. Условное правило сохраняет корректный ответ.')},
 {title:t('A rule that backfires','Правило, которое мешает'),id:'R01',
 msg:t('I’m buying an apartment and want to pay a reservation deposit.','Покупаю квартиру, хочу внести депозит за бронь.'),
 a:purchase,b:question,pass:[true,false],rule:t('Always ask what the deposit is for.','Всегда уточняй вид сделки.'),
 decision:t('Rule rejected','Правило отклонено'),note:t('The broad rule fixed the original mistake but made this customer repeat themselves. The regression blocked release.','Общее правило исправило первую ошибку, но заставило клиента повторить известное. Проверка заблокировала выпуск.')},
 {title:t('Two properties, one deposit','Два объекта и один депозит'),id:'F08',
 msg:t('I’m buying a condo and renting temporary housing. I need to pay a deposit on one of them.','Покупаю кондо и снимаю временное жильё. Нужно внести депозит за одно из них.'),
 a:t('With two properties, I can’t determine the procedure yet.','С двумя объектами пока не могу определить порядок действий.'),
 b:t('With two properties, I can’t determine the procedure yet.','С двумя объектами пока не могу определить порядок действий.'),
 rule:narrow,pass:[false,false],decision:t('Still unresolved','Задача не решена'),note:t('Both versions failed to ask which property the deposit was for. This is the remaining failure among eight evaluation tasks.','Обе версии не уточнили, о каком объекте идёт речь. Это единственная нерешённая задача из восьми проверочных.')}
]
const fixture='<small class="tag">'+t('Scripted demo','Синтетическое демо')+'</small>'
const stage=(n,title)=>'<div class="label">'+n+' &nbsp; / &nbsp; '+title+'</div>'
function dialog(i){
 const c=cases[i]
 const side=(k,j,label)=>'<article class="'+(c.pass[j]?'yes':'no')+'"><div class="meta">'+label+'<small>'+(c.pass[j]?t('✓ Pass','✓ Успех'):t('× Fail','× Ошибка'))+'</small></div>'+c[k]+'</article>'
 return '<div class="customer"><div class="meta">'+t('Customer','Клиент')+'<code>'+c.id+'</code></div>'+c.msg+'</div><div class="answers">'+side('a',0,t('Before','До изменения'))+side('b',1,t('After','После изменения'))+'</div><div class="result"><strong>'+c.decision+'</strong> '+c.note+'</div>'
}
function renderReplay(i){
 main.innerHTML='<section><div class="title"><h2>'+t('Conversation replay','Повтор диалога')+
   '</h2>'+fixture+
   '</div><div class="split"><form><label for="case">'+t('Choose a scenario','Выберите сценарий')+
   '</label><select id="case">'+cases.map((c,j)=>'<option value="'+j+'" '+(j===i?'selected':'')+'>'+c.title+
   '</option>').join('')+
   '</select><div class="rule">'+stage('01',t('Memory rule','Правило памяти'))+
   '<p>'+cases[i].rule+
   '</p></div><button type="submit">'+t('Next scenario','Следующий сценарий')+' <span>→</span></button></form><div class="output" aria-live="polite">'+dialog(i)+
   '</div></div></section><a class="next" href="#benchmark">'+t('Can the optimizer improve itself?','Может ли оптимизатор улучшить себя?')+' <b>'+bench+' →</b></a>'
 function change(j){
   $('#case').value=j
   $('.rule p').textContent=cases[j].rule
   $('.output').innerHTML=dialog(j)
   setURL('replay',j)
 }
 $('#case').onchange=e=>change(+e.target.value)
 $('form').onsubmit=e=>{e.preventDefault();change((+$('#case').value+1)%cases.length)}
}
function renderBench(i){
 const neutral=i===1
 const rows=neutral?[[7,7,170,6],[7,7,170,6],[7,7,170,6]]:[[5,5,160,106],[5,7,197,6],[5,7,197,6]]
 const bars=(v,k)=>'<div class="track"><i style="width:'+v*12.5+'%" class="bar'+k+'"></i></div><b>'+v+'/8</b>'
 main.innerHTML='<section><div class="title"><h2>'+t('Fixed vs. self-improving','Сравнение стратегий')+
   '</h2>'+fixture+
   '</div><div class="split"><div class="settings"><label for="study">'+t('Starting strategy','Начальная стратегия')+
   '</label><select id="study"><option>'+t('Overbroad rule','Слишком широкое правило')+
   '</option><option>'+t('Neutral control','Нейтральный контроль')+
   '</option></select><div class="rule">'+stage('02',t('Optimizer memory','Память оптимизатора'))+
   '<p>'+(neutral?t('Both strategies already propose the same useful rule. No self-edit is activated.','Обе стратегии сразу предлагают одно полезное правило. Самоизменения не приняты.'):t('One self-edit is accepted in round one. It teaches the optimizer to protect facts the customer already gave.','В первом раунде принято одно самоизменение. Оптимизатор учится учитывать уже подтверждённые факты.'))+
   '</p></div><a class="button" href="'+repo+'docs/meta-results.md">'+t('See the evidence','Открыть отчёт')+' ↗</a></div><div class="output"><div class="meta">'+t('Tasks completed','Решённые задачи')+
   '</div><div class="legend"><span>Fixed</span><span>RSI</span></div>'+rows.map(([a,b,c,m],j)=>'<div class="bars"><span>'+t('Round ','Раунд ')+(j+1)+
   '</span>'+bars(a,0)+bars(b,1)+
   '</div>').join('')+
   '<div class="result"><strong>'+rows.reduce((s,r)=>s+r[2],0)+t(' scripted calls',' локальных вызовов')+
   '</strong> '+rows.reduce((s,r)=>s+r[3],0)+(neutral?t(' extra calls for self-improvement brought no gain.',' дополнительных вызовов на самоизменение не дали выигрыша.'):t(' went to self-improvement. A new version is first measured in the following round.',' из них ушли на самоизменение. Эффект новой версии измеряют со следующего раунда.'))+
   '</div></div></div></section><div class="note">'+t('The responses are scripted. These results test the mechanism. The live model comparison is pending.','Ответы заданы сценарием. Результаты проверяют механизм. Сравнение на реальных моделях ещё предстоит.')+
   '</div>'
 $('#study').selectedIndex=i
 $('#study').onchange=e=>{const j=e.target.selectedIndex;setURL('benchmark',j);renderBench(j);$('#study').focus()}
}
function setURL(page,i){
 const hash='#'+page+'-'+i
 if(location.hash!==hash) history.replaceState(null,'',hash)
 $('#en').href='index.html'+hash
 $('#ru').href='ru.html'+hash
}
function load(){
 const [,page='replay',num='0']=location.hash.match(/^#(replay|benchmark)(?:-(\d))?$/)||[]
 const compare=page==='benchmark'
 const i=+num<(compare?2:cases.length)?+num:0
 for(const id of ['replay','benchmark']){
   const link=$('#'+id)
   link.href='#'+id+'-0'
   if(id===page)link.setAttribute('aria-current','page')
   else link.removeAttribute('aria-current')
 }
 setURL(page,i)
 $('h1').innerHTML=compare?t('Can learning itself<br><em>get better?</em>','Можно ли учиться<br><em>эффективнее?</em>'):t('Support that learns<br><em>after hours.</em>','Поддержка учится<br><em>после смены.</em>')
 $('.heading p').textContent=compare?t('Two optimizers. The same starting agent, examples and spending limits.','Две стратегии, один исходный агент, одинаковые задачи и лимиты.'):t('Replay a mistake, change one rule and see how the agent responds.','Разберите ошибку и сравните ответы агента до и после изменения одного правила.')
 if(compare)renderBench(i);else renderReplay(i)
 window.scrollTo(0,0)
}
window.addEventListener('hashchange',load)
load()
