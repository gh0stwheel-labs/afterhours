// Offline viewer for completed pairs only. Run from the repository root.
const fs = require('node:fs')
const {accuracyChart} = require('../site/accuracy.js')
const read = name => fs.readFileSync(name,'utf8')
const source = JSON.parse(read('reports/population-en/summary.json'))
const runs = Object.entries(source).map(([seed,correct])=>{
  if(!/^\d+$/.test(seed)) throw new Error('Invalid seed')
  return '<section><h2>Seed '+seed+'</h2>'+accuracyChart({correct,cases:48},'ru')+'</section>'
})
const css = read('site/style.css').replace(/^@font-face.*$/m,'')
const html = `<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Afterhours · Результаты по запускам</title>
<style>${css}
body{font-family:system-ui,sans-serif}main.wrap{max-width:800px;padding:36px 0}
section{padding:32px 0;border-bottom:1px solid var(--line)}
h1,:lang(ru) h1{margin:0 0 14px;font-size:32px;max-width:none}
</style>
<main class="wrap"><h1>Afterhours · Точность по поколениям</h1>
<p>Qwen3 4B · 48 запросов на английском · Завершено пар на момент выгрузки — ${runs.length}.</p>
<p>Итог — поколение 20. Пик — лучший из пяти замеров и первое поколение, где он достигнут. Накопленный максимум вычисляется после отбора и не влияет на выбор промпта.</p>
${runs.join('')}</main><script>${read('site/accuracy.js')}</script></html>`
fs.writeFileSync('reports/population-accuracy.html',html)
