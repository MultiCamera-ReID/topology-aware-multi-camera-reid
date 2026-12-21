"""Make a local validation browser from appearance.json and sibling crops."""

import argparse
import json
from pathlib import Path

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SCOUT · Appearance retrieval</title>
<style>
body{background:#101926;color:#eff4f8;font:16px system-ui;margin:5vw auto;max-width:1160px;padding:0 20px}
small,label{color:#a7bfce}h1{font-size:clamp(22px,4vw,36px)}
nav,section{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
button,select{font:inherit;border:1px solid #52667d;background:#1c3045;color:white;padding:8px;border-radius:6px}
article{background:#1d2a3b;padding:13px;flex:1;min-width:130px;border-radius:10px}
article:first-child{outline:2px solid #7cbbef}img{width:100%;height:240px;object-fit:contain;background:#111a25;margin:12px 0}
section{margin:25px 0}b{display:block;font-size:14px}p{line-height:1.6;color:#bcceda}
</style>
<small>SCOUT / SEQUENCE 1 / VALIDATION ONLY</small><h1>Cross-camera appearance search</h1>
<p id="summary"></p>
<nav><button id="prev">Previous</button><select id="query" aria-label="Query"></select>
<button id="next">Next</button><label><input type="checkbox" id="errors"> Only incorrect first results</label>
<label><input type="checkbox" id="labels" checked> Show reference labels</label></nav>
<section id="cards"></section>
<p>Each card shows one of three observations used to represent a person in a camera.
The score is cosine similarity. The query camera is excluded. Reference labels are used to check the ranking.</p>
<small>Private academic review · Keep images and report together on authorized storage.</small>
<script>
const report=REPORT_DATA;
const el=id=>document.getElementById(id), q=el('query');
const m=report.annotated_views;
el('summary').textContent=m.queries+' annotated views · Rank-1 '+(100*m.rank_1).toFixed(2)+'% · mAP '+(100*m.mAP).toFixed(2)+'% · Frozen ViT-B/16';
function render(){
 const row=report.results[q.value],cards=el('cards');cards.replaceChildren();if(!row)return;
 [{key:row.query,camera:row.camera},...row.hits].forEach((item,i)=>{
 const c=document.createElement('article'),img=new Image(),b=document.createElement('b');
 c.textContent=(i?'#'+i:'Query')+' · Cam '+item.camera;
 img.src='pilot_crops/'+encodeURIComponent(item.key);img.alt='Camera '+item.camera;
 b.textContent=i?item.score.toFixed(4):'Reference view';
 if(i&&el('labels').checked){b.textContent+=item.correct?' · Same ID':' · Different ID';b.style.color=item.correct?'#73dfbf':'#ffa297'}
 c.append(img,b);cards.append(c);
 });
}
function fill(){q.replaceChildren();report.results.forEach((r,i)=>{
 if(!el('errors').checked||report.top1_errors.includes(i))q.add(new Option('Query '+i,i));
});render()}
function move(d){if(q.length)q.selectedIndex=(q.selectedIndex+d+q.length)%q.length;render()}
q.onchange=el('labels').onchange=render;el('errors').onchange=fill;
el('prev').onclick=()=>move(-1);el('next').onclick=()=>move(1);fill();
</script></html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    data = parser.parse_args().data
    report = json.loads((data / "appearance.json").read_text())
    for row in report["results"]:
        for key in [row["query"], *(hit["key"] for hit in row["hits"])]:
            if Path(key).name != key or not (data / "pilot_crops" / key).is_file():
                raise ValueError("Missing or invalid crop")
    payload = json.dumps(report).replace("<", r"\u003c")
    (data / "appearance.html").write_text(
        PAGE.replace("REPORT_DATA", payload), encoding="utf8"
    )


if __name__ == "__main__":
    main()
