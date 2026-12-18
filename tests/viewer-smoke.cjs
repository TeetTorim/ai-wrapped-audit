const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const example = fs.readFileSync(path.join(root, 'examples', 'wrapped.example.json'), 'utf8');
const elements = new Map(), keys = new Map();
class Element {
  constructor() {
    this.children = []; this.events = {}; this.attrs = {}; this.dataset = {}; this.style = {};
    this.classList = { toggle() {} };
  }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(key, value) { this.attrs[key] = value; }
  getAttribute(key) { return this.attrs[key]; }
  removeAttribute(key) { delete this.attrs[key]; }
  addEventListener(type, fn) { this.events[type] = fn; }
  focus() {}
  scrollIntoView() {}
  matches() { return false; }
  cloneNode() { return new Element(); }
  get content() { return this; }
  get firstElementChild() { return this; }
}
const byId = k => { if (!elements.has(k)) elements.set(k, new Element()); return elements.get(k); };
const ctx = {document: {
  getElementById: byId, createElement: () => new Element(), createTextNode: s => s
}, window: {
  print() {}, addEventListener(k, fn) { keys.set(k, fn); }
}};
assert.match(html, /connect-src 'none'/);
const js = html.match(/<script>([\s\S]+?)<\/script>/)[1];
vm.runInNewContext(js, ctx);
const visible = () => byId('main').children.filter(n => !n.hidden);
const allText = x => typeof x === 'string' ? x : (x.textContent ?? '') + x.children.map(allText).join(' ');
const load = raw => byId('file').events.change({target: {files:[{size: raw.length, text: async () => raw, name:'synthetic.json'}]}});
(async () => {
  assert.equal(visible().length, 1);
  byId('next').events.click();
  assert.match(byId('counter').textContent, /^2 \/ /);
  keys.get('keydown')({key:'ArrowLeft',target: new Element(),preventDefault() {}});
  assert.match(byId('counter').textContent, /^1 \/ /);
  await load(example);
  assert.match(allText(byId('main')), /Synthetic example/);
  const marker = '<img src=x onerror=alert(1)>';
  await load(JSON.stringify({label:'Test',period:'2026',coverage:marker,metrics:[{label:'Zero',value:0}]}));
  assert.match(allText(byId('main')), /<img src=x onerror=alert\(1\)>/);
  assert.match(allText(byId('main')), /0.*Zero/);
  await load('{ broken ');
  assert.match(allText(byId('main')), /<img src=x onerror=alert\(1\)>/);
  assert.equal(byId('status').dataset.error,'true');
  byId('reset').events.click();
  assert.equal(visible().length,1);
  console.log('Viewer: demo, controls, keyboard, report import, literal unsafe text, zero, invalid input and reset passed.');
})().catch(err => { console.error(err); process.exitCode = 1; });
