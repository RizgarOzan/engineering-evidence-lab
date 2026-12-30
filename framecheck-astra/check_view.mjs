// Narrow DOM substitute for the viewer's pure state transitions. No layout engine.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const html=fs.readFileSync('index.html','utf8');
function element(){
  return {children:[],setAttribute(k,v){this[k]=v},appendChild(child){this.children.push(child)}};
}
const nodes=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m=>[m[1],element()]));
const document={getElementById:id=>nodes[id],createElement:element};
vm.runInNewContext(html.match(/<script>([\s\S]+?)<\/script>/)[1],{document});
assert.equal(nodes.field.textContent,'unit#1.target_id: 90 vs 91');
assert.equal(nodes.rail.children.length,12);
for(const button of nodes.rail.children){
  button.onclick();
  assert.equal(button['aria-pressed'],'true');
  assert.equal(nodes.rail.children.filter(b=>b['aria-pressed']==='true').length,1);
  assert.equal(nodes.tick.textContent,'Tick '+button.textContent+' / 12');
}
nodes.scrub.oninput({target:{value:'2'}});
assert.equal(nodes.status.textContent,'input-only');
assert.match(nodes.why.textContent,/888/);
nodes.scrub.oninput({target:{value:'8'}});
assert.equal(nodes.status.textContent,'rejoin');
assert.equal(nodes.left.textContent,nodes.right.textContent);
for(const [,href] of html.matchAll(/href="([^"]+)"/g)) {
  if(href === "https://rizgarozan.github.io/engineering-evidence-lab/") continue;
  assert.ok(fs.existsSync(href),href);
}
console.log('Node DOM stub: default split, all 12 selections, exclusive pressed states, two slider changes and evidence links passed.');
