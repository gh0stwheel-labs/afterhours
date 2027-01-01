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

function meanSeries(stats,arm) {
  const {checkpoints,best_so_far} = stats.arms[arm]
  const values = checkpoints.map(v=>v.total)
  const best = best_so_far.map(v=>v.total)
  return {generations:[0,5,10,15,20], values, best, final:values.at(-1), peak:best.at(-1),
    sd:checkpoints.map(v=>v.sd_pp), bestSD:best_so_far.map(v=>v.sd_pp)}
}

function accuracyChart(run, language) {
  const ru = language === 'ru'
  const t = (en,rus) => ru ? rus : en
  const mean = Boolean(run.stats)
  const total = mean ? 48*run.runs.length : run.cases
  const format = n => n.toFixed(2).replace('.',ru?',':'.')
  const pct = n => format(100*n/total)+'%'
  const arms = ['fixed','rsi']
  const series = arms.map(arm => mean ? meanSeries(run.stats,arm) : accuracySeries(run,arm))
  const names = ['Fixed','RSI']
  const generations = series[0].generations
  const generation = t('Generation','Поколение')
  const x = i => 100*generations[i]/generations.at(-1)
  const y = n => 100-100*n/total
  const legend = series.map((s,i) =>
    '<tr class="'+arms[i]+'"><th scope="row">'+names[i]+'</th><td><b>'+pct(s.final)+'</b> <small>'+s.final+'/'+total+'</small></td>'+
    '<td><b>'+pct(s.peak)+'</b> <small>'+(mean ? t('mean','среднее') : t('Gen ','Пок. ')+s.first)+'</small></td>'+(mean ? '<td>'+format(s.sd.at(-1))+'</td>' : '')+'</tr>'
  ).join('')
  const bands = mean ? series.map((s,k)=>{
    function band(values,sd,mode){
      const upper=values.map((n,i)=>{
        const h=y(n)-sd[i]
        return (i && mode==='running'?'H'+x(i)+'V':'L'+x(i)+' ')+h
      }).join('').replace('L','M')
      const lower=values.map((_,i)=>{
        const j=values.length-1-i
        const h=y(values[j])+sd[j]
        return (i && mode==='running'?'V'+h+'H'+x(j):'L'+x(j)+' '+h)
      }).join('')
      return '<path class="'+mode+'" d="'+upper+lower+'Z"/>'
    }
    return '<svg class="band '+arms[k]+'" viewBox="0 0 100 100" preserveAspectRatio="none">'+
      band(s.values,s.sd,'observed')+band(s.best,s.bestSD,'running')+'</svg>'
  }).join('') : ''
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
    '<th>'+t('Final Accuracy','Итоговая точность')+'</th><th>'+t('Peak Accuracy','Пиковая точность')+'</th>'+
    (mean?'<th>'+t('Final SD, pp','SD итога, п. п.')+'</th>':'')+'</tr></thead><tbody>'+legend+'</tbody></table>'+
    '<div class="switch" role="group" aria-label="'+t('Chart metric','Метрика графика')+'">'+
    '<button data-mode="observed" aria-pressed="true">'+t('Checkpoint accuracy','Точность')+'</button>'+
    '<button data-mode="running" aria-pressed="false">'+t('Best-so-far','Лучшее к этому моменту')+'</button></div>'+
    '<div class="plot" aria-hidden="true">'+grid+bands+lines+ticks+'</div><div class="caption">'+generation+(mean?t(' · Shading shows ±1 SD across seeds',' · Полоса показывает ±1 стандартное отклонение по запускам'):'')+'</div>'+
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
if (typeof module !== 'undefined') module.exports = {accuracySeries,meanSeries,accuracyChart}
