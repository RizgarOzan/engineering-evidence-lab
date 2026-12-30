"use strict";
const byId = id => document.getElementById(id);
function add(parent, tag, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

const sample = byId("sample"), mask = byId("mask");
run.examples.forEach((item, i) => {
  const option = add(sample, "option", "Digit " + item.label + (i === 10 ? " · model error" : " · correct"));
  option.value = i;
});
sample.value = "10";

function update() {
  const item = run.examples[sample.value];
  const n = mask.valueAsNumber;
  const pixels = item.pixels.map((x,i) => i >= (8-n)*8 ? 0 : x);
  const scores = classify(run, pixels);
  const best = scores.indexOf(Math.max(...scores));
  byId("count").textContent = n + " / 8";
  byId("identity").textContent = "8 × 8 · #" + item.id;
  const image = byId("image");
  image.setAttribute("aria-label", "Handwritten " + item.label + ", bottom " + n + " rows covered");
  image.replaceChildren();
  pixels.forEach((p,i) => {
    const tile = add(image, "i");
    if (i >= (8-n)*8) tile.className = "covered";
    else tile.style.backgroundColor = "rgb(155 204 252 / " + (p/16) + ")";
  });
  const status = byId("readout");
  status.textContent = (n ? "Edited " : "Label ") + item.label + " → ";
  add(status, best === item.label ? "b" : "strong", "predicted " + best);
  byId("bars").replaceChildren();
  scores.forEach((p,i) => {
    const row = add(byId("bars"), "li");
    if (i === best) row.className = "winner";
    add(row, "span", i);
    add(add(row, "b"), "i").style.width = (p*100) + "%";
    add(row, "span", p < .00005 ? "<0.01%" : (100*p).toFixed(2)+"%");
  });
}
function restore() {
  mask.value = 0;
  update();
}
sample.onchange = restore;
mask.oninput = update;
byId("reset").onclick = restore;
const t = run.timing;
byId("metrics").textContent = run.correct + "/" + run.test + " correct (" +
  (100*run.correct/run.test).toFixed(2) + "%) · p50 " + (t.p50_ns/1000).toFixed(3) +
  " µs · p95 " + (t.p95_ns/1000).toFixed(3) + " µs";
const matrix = document.querySelector("table");
const head = add(add(matrix,"thead"),"tr");
add(head,"th","True");
const body = add(matrix,"tbody");
run.confusion.forEach((counts,i) => {
  add(head,"th",i).scope = "col";
  const row = add(body,"tr");
  add(row,"th",i).scope = "row";
  counts.forEach((v,j) => {
    const cell = add(row,"td",v);
    if (i !== j && v) cell.className = "error";
  });
});
restore();
byId("instrument").hidden = false;
