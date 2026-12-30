"use strict";
function classify(model, pixels) {
  if (pixels.length !== 64 || pixels.some(x => !Number.isInteger(x) || x < 0 || x > 16))
    throw new RangeError("Expected 64 integer pixels from 0 to 16");
  const logits = model.weights.map((row, i) =>
    row.reduce((sum, w, j) => sum + w * pixels[j] / 16, model.bias[i]));
  const peak = Math.max(...logits);
  const exp = logits.map(x => Math.exp(x - peak));
  const total = exp.reduce((a,b) => a+b);
  return exp.map(v => v / total);
}
if (typeof module !== "undefined") module.exports = classify;
