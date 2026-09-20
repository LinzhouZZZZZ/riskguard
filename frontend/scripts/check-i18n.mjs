import fs from 'node:fs';
import assert from 'node:assert/strict';
import {parse} from '@babel/parser';
import traverseModule from '@babel/traverse';
const traverse=traverseModule.default||traverseModule;
const messages=JSON.parse(fs.readFileSync(new URL('../src/messages.json',import.meta.url),'utf8'));
const source=['main.jsx','Operations.jsx'].map(name=>fs.readFileSync(new URL('../src/'+name,import.meta.url),'utf8').replace(/^import .*$/gm,'')).join('\n');
const ast=parse(source,{sourceType:'module',plugins:['jsx']});
const slots=text=>[...text.matchAll(/\{(\d+)\}/g)].map(m=>m[1]).sort().join(',');
for(const [key,translations] of Object.entries(messages)){
  for(const language of ['en','fr']){
    assert.equal(typeof translations[language],'string',`${key}: missing ${language}`);
    assert.ok(translations[language].length,`${key}: empty ${language}`);
    assert.equal(slots(translations[language]),slots(key),`${key}: placeholder mismatch in ${language}`);
  }
}
let calls=0;
traverse(ast,{CallExpression(p){
  if(p.node.callee.type==='Identifier'&&p.node.callee.name==='t'&&p.node.arguments[0]?.type==='StringLiteral'){
    const key=p.node.arguments[0].value;
    assert.ok(messages[key],`Missing message: ${key}`);
    calls++;
  }
}});
console.log(`Translation checks passed: ${Object.keys(messages).length} bilingual messages, ${calls} UI references.`);
