'use strict'

// Keep integer counts until display. When peaks tie, report their first occurrence.
function accuracySeries(run, arm) {
  const generations = Object.keys(run.correct).map(Number).sort((a,b) => a-b)
  if (generations.join() !== '0,5,10,15,20' || run.cases !== 48) {
    throw new Error('Expected the five completed population checkpoints')
  }
  const values = generations.map(g => run.correct[g][arm])
  if (values.some(n => !Number.isInteger(n) || n < 0 || n > run.cases)) {
    throw new Error('Invalid case count')
  }
  let peak = 0
  const best = values.map(n => (peak = Math.max(peak,n)))
  return {generations, values, best, final:values.at(-1), peak, first:generations[values.indexOf(peak)]}
}

function accuracyChart(run, language) {
  const ru = language === 'ru'
  const t = (en,rus) => ru ? rus : en
  const pct = n => (100*n/run.cases).toFixed(2).replace('.',ru?',':'.')+'%'
  const arms = ['fixed','rsi']
  const series = arms.map(arm => accuracySeries(run,arm))
  const names = ['Fixed','RSI']
  const generations = series[0].generations
  const generation = t('Generation','Поколение')
  const x = i => 100*generations[i]/generations.at(-1)
  const y = n => 100-100*n/run.cases
  const legend = series.map((s,i) =>
    '<tr class="'+arms[i]+'"><th scope="row">'+names[i]+'</th><td><b>'+pct(s.final)+'</b> <small>'+s.final+'/'+run.cases+'</small></td>'+
    '<td><b>'+pct(s.peak)+'</b> <small>'+t('Gen ','Пок. ')+s.first+'</small></td></tr>'
  ).join('')
  const lines = series.map((s,k) => {
    const path = s.values.map((n,i) => x(i)+','+y(n)).join(' ')
    const best = s.best.map((n,i) => (i?'H'+x(i)+'V':'M0 ')+y(n)).join(' ')
    const markers = s.values.map((n,i) => {
      const base = 'left:'+x(i)+'%;top:'
      return '<i class="observed" style="'+base+y(n)+'%"></i><i class="running" style="'+base+y(s.best[i])+'%"></i>'
    }).join('')
    return '<div class="line '+arms[k]+'"><svg viewBox="0 0 100 100" preserveAspectRatio="none">'+
      '<polyline class="observed" points="'+path+'" vector-effect="non-scaling-stroke"/>'+
      '<path class="running" d="'+best+'" vector-effect="non-scaling-stroke"/></svg>'+markers+'</div>'
  }).join('')
  const grid = [0,25,50,75,100].map(n=>'<div class="gridline" style="top:'+(100-n)+'%"><span>'+n+'%</span></div>').join('')
  const ticks = generations.map((g,i)=>'<span class="tick" style="left:'+x(i)+'%">'+g+'</span>').join('')
  const rows = generations.map((g,i) => '<tr><th scope="row">'+g+'</th>'+series.map(s =>
    '<td>'+pct(s.values[i])+'</td><td>'+pct(s.best[i])+'</td>').join('')+'</tr>').join('')
  const accuracy = t('Accuracy','Точность')
  const high = t('Best-so-far','Максимум')
  const columns = names.map(n=>'<th colspan="2" scope="colgroup">'+n+'</th>').join('')
  return '<div class="accuracy"><table class="summary"><thead><tr><th>'+t('Strategy','Стратегия')+'</th>'+
    '<th>'+t('Final Accuracy','Итоговая точность')+'</th><th>'+t('Peak Accuracy','Пиковая точность')+'</th></tr></thead><tbody>'+legend+'</tbody></table>'+
    '<div class="switch" role="group" aria-label="'+t('Chart metric','Метрика графика')+'">'+
    '<button data-mode="observed" aria-pressed="true">'+t('Checkpoint accuracy','Точность')+'</button>'+
    '<button data-mode="running" aria-pressed="false">'+t('Best-so-far','Лучшее к этому моменту')+'</button></div>'+
    '<div class="plot" aria-hidden="true">'+grid+lines+ticks+'</div><div class="caption">'+generation+'</div>'+
    '<details><summary>'+t('All five checkpoints','Все пять измерений')+'</summary>'+
    '<table class="checkpoints"><thead><tr><th rowspan="2">'+t('Gen','Пок.')+'</th>'+columns+'</tr><tr>'+
    ('<th>'+accuracy+'</th><th>'+high+'</th>').repeat(2)+'</tr></thead><tbody>'+rows+'</tbody></table></details></div>'
}

if (typeof document !== 'undefined') {
  document.addEventListener('click', event => {
    const button = event.target.closest('button[data-mode]')
    if (!button) return
    const panel = button.closest('.accuracy')
    panel.classList.toggle('show-best',button.dataset.mode === 'running')
    panel.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed',String(b===button)))
  })
}
if (typeof module !== 'undefined') module.exports = {accuracySeries,accuracyChart}
