import messages from './messages.json';

const supported=['zh','en','fr'];
let language='zh';
try { const saved=localStorage.getItem('riskguard.language'); if(supported.includes(saved))language=saved; } catch {}
export const getLanguage=()=>language;
export const locale=()=>({zh:'zh-CN',en:'en-AU',fr:'fr-FR'}[language]);
export function t(key,...values){
  const message=language==='zh'?key:(messages[key]?.[language]??key);
  return message.replace(/\{(\d+)\}/g,(_,index)=>String(values[Number(index)]??''));
}
function documentLanguage(){
  document.documentElement.lang=locale();
  document.title={zh:'RiskGuard · 风险运营工作台',en:'RiskGuard · Risk Operations',fr:'RiskGuard · Gestion des risques'}[language];
}
export function setLanguage(next){
  if(!supported.includes(next))return;
  language=next;
  try{localStorage.setItem('riskguard.language',next)}catch{}
  documentLanguage();
  window.dispatchEvent(new Event('riskguard-language'));
}
// Stable data catalogues resolve display names in the current language on access.
// API identifiers, entered customer data and stored investigation notes never change.
const proxies=new WeakMap();
export function localize(object){
  if(proxies.has(object))return proxies.get(object);
  const proxy=new Proxy(object,{get(target,key,receiver){
    const value=Reflect.get(target,key,receiver);
    if(typeof value==='string')return t(value);
    if(value&&typeof value==='object')return localize(value);
    return value;
  }});
  proxies.set(object,proxy);
  return proxy;
}
documentLanguage();
