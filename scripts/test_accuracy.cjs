const assert = require('node:assert/strict')
const {accuracySeries,accuracyChart} = require('../site/accuracy.js')
const run = require('../breeder/results/population-1000.json')
const fixed = accuracySeries(run,'fixed')
assert.deepEqual(fixed.best,[24,25,25,25,25])
assert.equal(fixed.first,5)
assert.equal(fixed.final,25)
assert.deepEqual(accuracySeries(run,'rsi').best,[24,24,24,24,35])
const synthetic = {cases:48,correct:{0:{rsi:2},5:{rsi:3},10:{rsi:8},15:{rsi:5},20:{rsi:4}}}
const regression = accuracySeries(synthetic,'rsi')
assert.deepEqual(regression.best,[2,3,8,8,8])
assert.equal(regression.peak,8)
assert.equal(regression.first,10)
assert.equal(regression.final,4)
assert.throws(()=>accuracySeries({cases:48,correct:{}},'fixed'))
assert.match(accuracyChart(run,'en'),/72.92%/)
assert.match(accuracyChart(run,'ru'),/52,08%/)

const {meanSeries} = require('../site/accuracy.js')
const report = require('../breeder/results/population.json')
assert.equal(report.runs.length,10)
for (const arm of ['fixed','rsi']) {
  const mean = meanSeries(report.stats, arm)
  for (const field of ['values','best']) {
    assert.deepEqual(mean[field], mean.generations.map((_,i)=>
      report.runs.reduce((sum,r)=>sum+accuracySeries(r,arm)[field][i],0)))
  }
}
const chart = accuracyChart(report,'en')
assert.match(chart,/68\.54%/)
assert.match(chart,/71\.25%/)
assert.match(chart,/Final SD, pp/)
assert.match(chart,/10\.21/)
assert.match(accuracyChart(report,'ru'),/66,25%/)
assert.match(accuracyChart(report.runs[1],'ru'),/81,25%/)
assert.doesNotMatch(chart,/undefined|NaN/)
