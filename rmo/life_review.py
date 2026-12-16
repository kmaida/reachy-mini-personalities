"""Offline reader for life_check.py. No API calls. Give it a completed run folder."""

import json
import sys
from pathlib import Path

from life_check import load, visits

PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sixty days with RMO</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f9f6ef;color:#222f32;font:17px/1.55 system-ui,sans-serif}
main{max-width:980px;margin:auto;padding:4vh 5vw}header,nav{display:flex;align-items:center;justify-content:space-between;gap:12px}
h1,h2{font-family:Georgia,serif;line-height:1.1}h1{font-size:clamp(32px,5vw,58px);margin:.4em 0}
h2{font-size:28px}small,b{font-size:14px;letter-spacing:.04em}small{color:#526063}
article,details{background:#fffdf8;border:1px solid #dcd6cb;padding:16px 20px;border-radius:14px;margin:14px 0}
summary{cursor:pointer;font-weight:600}button{font:inherit;border:1px solid #c9c4b7;border-radius:20px;
padding:6px 15px;color:inherit;background:transparent;cursor:pointer}button[aria-pressed=true],button.primary{background:#184946;color:white}
button:disabled{opacity:.4;cursor:default}button:focus-visible{outline:3px solid #d66b1c}
section{display:flex;gap:6px;flex-wrap:wrap}article p{margin:6px 0 15px}progress{width:100%;accent-color:#bf5817}
strong{color:#a4460b}nav{margin:22px 0}footer{color:#536467;font-size:14px}
</style>
<main><header><strong>RMO / FAMILY LAB</strong><small id="count"></small></header>
<h1>Sixty days with RMO</h1>
<progress max="12" value="0"></progress>
<div id="view"></div>
<footer>All conversations are fictional. Your ratings stay in this tab and reset on reload.</footer></main>
<script>
const data=DATA_HERE;
const names={baseline:'Regular RMO',reflection:'With reflection',fork:'Same memories, thought withheld'};
let i=0, votes=data.map(()=>[null,null,null]);
const view=document.querySelector('#view');
function add(parent,tag,text){let node=document.createElement(tag);node.textContent=text;parent.append(node);return node}
function btn(parent,label,action){let b=add(parent,'button',label);b.onclick=action;return b}
function go(n){i=n;render();window.scrollTo(0,0)}
function render(){
 view.replaceChildren();
 let complete=votes.filter(v=>!v.includes(null)).length;
 document.querySelector('progress').value=complete;
 document.querySelector('#count').textContent=complete+' / 12 rated';
 if(i===data.length){
  add(view,'h2','Your results');
  for(const [key,name] of Object.entries(names)){
   let s=data.map((d,k)=>votes[k][d.order.indexOf(key)]);
   add(view,'p',name+' · '+s.filter(x=>x===2).length+' standouts · '+s.filter(x=>x===1).length+' fits · '+s.filter(x=>x===0).length+' misses');
  }
  add(view,'p','Regular RMO lived through the same family conversations separately. The other two answers start with identical memories. Only one gets an optional private thought when available.');
  for(const [j,d] of data.entries()){
   let box=add(view,'details','');add(box,'summary','Day '+d.n+' · '+d.q);
   add(box,'p','Optional thought — '+(d.thought||'None available'));
   d.order.forEach((key,k)=>{add(box,'b',names[key]+' · '+['Miss','Fits','Standout'][votes[j][k]]);add(box,'p',d.answers[k])});
  }
  btn(view,'Back',()=>go(i-1));return;
 }
 let d=data[i];add(view,'h2','Day '+d.n+' · '+d.q);
 let box=add(view,'details','');add(box,'summary','Recent family conversations');
 d.events.forEach(s=>add(box,'p',s));
 add(view,'p','Rate each answer on its own. Does it sound like RMO? A standout develops an idea in a way that feels personal. Ties are welcome.');
 let next;
 d.answers.forEach((text,k)=>{
  let card=add(view,'article','');add(card,'b','ABC'[k]);add(card,'p',text||'(No spoken answer)');
  let group=add(card,'section','');
  ['Miss','Fits','Standout'].forEach((label,v)=>{
   let b=btn(group,label,()=>{votes[i][k]=v;render();view.querySelectorAll('article')[k].querySelectorAll('button')[v].focus({preventScroll:true})});
   b.setAttribute('aria-pressed',votes[i][k]===v);
  });
 });
 let nav=add(view,'nav','');btn(nav,'Previous',()=>go(i-1)).disabled=i===0;
 next=btn(nav,i===11?'Reveal results':'Next day',()=>go(i+1));next.disabled=votes[i].includes(null);next.className='primary';
}
render()
</script></html>"""


def make(out):
    base, exp = (load(out, k) for k in ("baseline", "reflection"))
    key = json.loads((out / "key.json").read_text())
    data = []
    for a, b in zip(base[4::5], exp[4::5]):
        n = a["n"]
        order = key[str(n)]
        replies = {"baseline": a["turns"][0], "reflection": b["turns"][0], "fork": b["fork"]}
        events = [f"Day {d} · {who} — {q}" for d in range(max(1, n - 7), n) for who, q in visits(d)]
        data.append(
            {
                "n": n,
                "order": order,
                "answers": [replies[k]["reply"] for k in order],
                "q": b["turns"][0]["question"],
                "thought": b["picked"],
                "events": events,
            }
        )
    return PAGE.replace("DATA_HERE", json.dumps(data).replace("<", r"\u003c"))


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    (directory / "review.html").write_text(make(directory))
