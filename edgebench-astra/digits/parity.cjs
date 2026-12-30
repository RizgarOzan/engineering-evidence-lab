const assert = require("node:assert/strict");
const fs = require("node:fs");
const classify = require("./infer.js");
const run = JSON.parse(fs.readFileSync(__dirname+"/run.js","utf8").slice(12,-2));
let delta = 0;
for (const sample of run.examples) {
  const scores = classify(run, sample.pixels);
  assert.equal(scores.length, 10);
  scores.forEach((p,i) => {delta = Math.max(delta, Math.abs(p-sample.scores[i]))});
  console.log(sample.id, sample.label, scores.indexOf(Math.max(...scores)),Math.max(...scores));
}
assert.equal(run.examples.length, 11);
assert.ok(delta < 1e-12);
for (const value of [-1,17,NaN,0.5]) assert.throws(()=>classify(run,Array(64).fill(value)),RangeError);
assert.throws(()=>classify(run,[1]),RangeError);
console.log("110 class scores, max absolute error",delta);
