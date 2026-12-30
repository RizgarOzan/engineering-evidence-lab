// Offline JS smoke test with DOM doubles. Does not test rendering or browser policies.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const html = fs.readFileSync(process.argv[2] || __dirname+"/evidence/report.html", "utf8");
const expectedScans = Number(process.argv[3] || 4);
assert.ok([4,48].includes(expectedScans));
const code = html.split("<script>")[1].split("</script>")[0];
const controls = new Map();
let exported;
class Element {
  constructor() { this.value=""; this.children=[]; }
  set id(value){ controls.set(value,this); }
  add(item){ this.children.push(item); }
  insertRow(){ return new Element(); }
  insertCell(){ return new Element(); }
  replaceChildren(){ this.children=[]; }
  append(...items){this.children.push(...items);}
  click(){exported=this.download;}
}
for (const name of ["stats","cases","scan","lines","flag","fields","note","notice","review"]){
  controls.set(name,new Element());
}
const get = key=>controls.get(key);
let patch;
vm.runInNewContext(code,{
  document: { getElementById:get, createElement:()=>new Element() },
  Option: class {constructor(name,index){this.value=index;this.name=name;}},
  Blob: class {constructor(items){patch=JSON.parse(items[0]);}},
  URL: {createObjectURL(){return "blob:mock";},revokeObjectURL(){}},
  setTimeout(fn){fn();}
});
assert.equal(get("cases").children.length,expectedScans);
assert.equal(get("total").value,"21.52");
get("note").value="Demo cross-check";
get("review").onsubmit({preventDefault(){}});
assert.equal(exported,undefined);
assert.match(get("notice").textContent,/must equal/);
get("total").value="121.52";
get("review").onsubmit({preventDefault(){}});
assert.equal(exported,"heldout-00-faded-review.json");
assert.equal(patch.before.total,"21.52");
assert.equal(patch.after.total,"121.52");
get("cases").value=String(expectedScans-1);
get("cases").onchange();
assert.equal(get("note").value,"");
console.log(`JS control flow passed: ${expectedScans} scans, invalid balance rejected, corrected patch prepared, form reset.`);
