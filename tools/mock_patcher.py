import base64, io
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "work" / "patcher_preview.html"


def url(path, scale=3):
    im = Image.open(path).convert("RGB")
    im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


title = "data:image/jpeg;base64," + base64.b64encode((ROOT / "html/poster.jpg").read_bytes()).decode()
shots = [(url(ROOT / "html/shots/1_story_upper.png", 1), "스토리 · 어퍼"), (url(ROOT / "html/shots/2_win_double_upper.png", 1), "승리 대사 · 더블 어퍼"),
         (url(ROOT / "html/shots/3_plate_double_upper.png", 1), "지명판 · 더블 어퍼")]
games = [
    ("sfz3j.zip", "ZERO 3", "스트리트 파이터 제로 3", "일본판 원본 세트 (980904)", "없음 · 원본 그대로", "기본 FBNeo"),
    ("sfz3up.zip", "ZERO 3 UPPER", "제로 3 어퍼", "Alpha 3 Upper (CPS-2) rc9 일본판", "arcadepatches", "CPS-2+ 지원 코어"),
    ("sfz3dup.zip", "DOUBLE UPPER", "제로 3 더블 어퍼 (MAX)", "Alpha 3 MAX (CPS-2) rc6 일본판", "arcadepatches", "CPS-2+ 지원 코어"),
    ("sfz3exj.zip", "ALPHA 3 EX", "알파 3 EX", "Alpha 3 EX rc1 일본판", "arcadepatches", "CPS-2+ 지원 코어"),
]
cards = "".join(
    f'<article class="game" data-file="{f}"><div class="tag">{en}</div><h3>{ko}</h3>'
    f'<dl><dt>넣을 파일</dt><dd><code>{f}</code></dd><dt>기반 판</dt><dd>{base}</dd><dt>필요한 패치</dt><dd>{need}</dd><dt>코어</dt><dd>{core}</dd></dl>'
    f'<div class="state">기다리는 중</div><div class="row"><button class="btn main" disabled>패치한 ROM 받기</button>'
    f'<button class="btn sub" disabled>IPS 패치만 받기</button></div></article>'
    for f, en, ko, base, need, core in games)
figs = "".join(f'<figure><img alt="{c}" src="{u}"><figcaption>{c}</figcaption></figure>' for u, c in shots)

page = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Street Fighter Zero 3 (스트리트 파이터 제로 3) 올인원 한글패치 v0.9 시안</title>
<style>
:root{--sky:#bfe0e1;--paper:#fff;--ink:#11122e;--muted:#55607a;--red:#d5101c;--yellow:#f7e016;--blue:#2033c0;--line:#cfdfe4}
*{box-sizing:border-box}
body{margin:0;padding:22px 14px 40px;background:var(--sky);color:var(--ink);font:15px/1.6 "Segoe UI","Malgun Gothic",sans-serif}
main{width:min(940px,100%);margin:0 auto;background:var(--paper);border:3px solid var(--ink);border-radius:16px;overflow:hidden;box-shadow:8px 8px 0 #11122e33}
.demo{background:var(--ink);color:var(--yellow);text-align:center;font-weight:700;font-size:13px;padding:6px}
header{padding:24px 30px 20px;background:var(--sky);border-bottom:3px solid var(--ink);position:relative;overflow:hidden}
header svg{position:absolute;right:-10px;top:-6px;width:210px;height:170px}
header>*:not(svg){position:relative}
.maker{display:inline-block;background:var(--ink);color:#fff;font-weight:800;font-size:12px;letter-spacing:.14em;padding:2px 10px;transform:skew(-10deg)}
h1{margin:8px 0 0;font:italic 900 clamp(30px,6.4vw,58px)/1.02 "Arial Black",Impact,sans-serif;letter-spacing:-.01em}
h1 .sf{display:block;font-size:.5em;color:var(--ink)}
h1 .z{color:var(--red);-webkit-text-stroke:2px var(--ink);text-shadow:4px 4px 0 var(--ink)}
h1 .ero{color:var(--yellow);-webkit-text-stroke:2px var(--ink);text-shadow:4px 4px 0 var(--ink)}
.ko{font-size:18px;font-weight:800;margin-top:6px}
.ver{display:inline-block;margin-top:8px;background:var(--red);color:#fff;border-radius:99px;padding:3px 12px;font:700 12px Consolas,monospace}
.stripe{height:7px;background:linear-gradient(90deg,var(--red) 0 40%,var(--yellow) 40% 70%,var(--blue) 70%)}
section{padding:22px 30px;border-bottom:1px solid var(--line)}
h2{margin:0 0 12px;font-size:18px;border-left:7px solid var(--red);padding-left:10px}
.hero{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:center}
img{display:block;width:100%;border:2px solid var(--ink);border-radius:8px;cursor:zoom-in}
.facts{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
.facts div{border:1px solid var(--line);border-radius:8px;padding:7px 11px}.facts small{display:block;color:var(--muted);font-size:11px}.facts b{font-size:14px}
.shots{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}figure{margin:0}figcaption{font-size:12px;color:var(--muted);margin-top:5px}
.hero .poster{max-height:560px;width:auto;max-width:100%;margin:0 auto;image-rendering:auto}
#drop{display:block;border:3px dashed var(--blue);background:#eef6f7;border-radius:12px;padding:22px;text-align:center;cursor:pointer}
#drop.over{background:#fffbd1}#drop b{display:block;font-size:17px}#drop span{font-size:12px;color:var(--muted)}#drop input{position:absolute;opacity:0;width:1px;height:1px}
#msg{min-height:22px;margin:8px 0 12px;font-size:13px;color:var(--muted)}
.games{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.game{border:2px solid var(--line);border-radius:12px;padding:14px;transition:.15s}
.game.on{border-color:var(--ink);box-shadow:5px 5px 0 var(--yellow)}
.tag{font:italic 900 13px "Arial Black",Impact,sans-serif;color:var(--red)}
h3{margin:0 0 8px;font-size:16px}
dl{display:grid;grid-template-columns:86px 1fr;gap:1px 8px;margin:0;font-size:12px}dt{color:var(--muted)}dd{margin:0;font-weight:600}
.state{margin:10px 0 6px;font-size:12px;color:var(--muted)}.on .state{color:var(--blue);font-weight:800}
.row{display:flex;gap:8px;flex-wrap:wrap}
.btn{flex:1;min-width:130px;border-radius:8px;padding:9px;font:800 13px inherit;font-family:inherit;border:2px solid var(--ink);cursor:pointer}
.main{background:var(--yellow);color:var(--ink)}.sub{background:#fff;color:var(--ink)}.btn:disabled{opacity:.35;cursor:default}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;vertical-align:top;padding:8px 8px;border-bottom:1px solid var(--line)}th{width:120px;color:var(--muted)}
footer{padding:14px 30px;font-size:12px;color:var(--muted)}
#zoom{position:fixed;inset:0;display:none;place-items:center;background:#000e;z-index:9;cursor:zoom-out}#zoom img{max-width:96vw;max-height:94vh;width:auto;border:0}
@media(max-width:700px){section,header,footer{padding-left:16px;padding-right:16px}.hero,.games,.shots{grid-template-columns:1fr}header svg{opacity:.35}}
</style></head><body><main>
<div class="demo">디자인 시안입니다. 패치 데이터가 들어 있지 않아 실제 패치는 하지 않습니다.</div>
<header>
<svg viewBox="0 0 210 170" aria-hidden="true"><path d="M20 128 C70 172 150 150 178 62 L200 76 L190 6 L128 38 L150 48 C132 112 80 138 20 128Z" fill="#f7e016" stroke="#11122e" stroke-width="5"/><path d="M34 146 C100 166 168 140 196 88" fill="none" stroke="#2033c0" stroke-width="9"/><path d="M48 158 C104 170 158 154 188 120" fill="none" stroke="#d5101c" stroke-width="7"/></svg>
<span class="maker">CAPCOM · CPS-2</span>
<h1><span class="sf">STREET FIGHTER</span><span class="z">Z</span><span class="ero">ERO</span> 3</h1>
<div class="ko">스트리트 파이터 제로 3 · 올인원</div>
<span class="ver">한글패치 v0.9</span>
</header><div class="stripe"></div>
<section class="hero"><img class="poster" alt="아케이드 전단" src="__TITLE__"><div><h2>게임 소개</h2>
<p>1998년에 나온 대전 격투 게임입니다. X·Z·V 세 가지 ISM 중 하나를 골라 싸웁니다. 원판과 어퍼·더블 어퍼·EX 네 가지를 이 페이지 하나에서 한글화합니다.</p>
<div class="facts"><div><small>개발·발매</small><b>CAPCOM</b></div><div><small>연도</small><b>1998</b></div><div><small>기판</small><b>CPS-2</b></div><div><small>장르</small><b>대전 격투</b></div></div></div></section>
<section><h2>한글 화면</h2><div class="shots">__FIGS__</div></section>
<section><h2>한글 패치</h2>
<label id="drop"><b>ROM ZIP 을 여기에 놓거나 눌러서 선택</b><span>어느 판인지 자동으로 알아봅니다. 여러 개를 한꺼번에 넣어도 됩니다. 파일은 이 브라우저 안에서만 처리됩니다.</span><input type="file" id="source" multiple accept=".zip"></label>
<p id="msg" role="status"></p>
<div class="games">__CARDS__</div>
<p style="font-size:13px;color:var(--muted)">설치: 받은 파일을 RetroArch 의 <code>system\\fbneo\\patched</code> 폴더에 복사하세요. 어퍼·더블 어퍼·EX 는 이 세트를 지원하는 FBNeo 코어가 따로 필요합니다(이 페이지에 들어 있지 않습니다).</p></section>
<section><h2>대상 ROM 과 번역 범위</h2><table>
<tr><th>번역한 것</th><td>승리 대사·스토리·데모 대사, ISM 이름, 지명판(어퍼는 영문 유지)</td></tr>
<tr><th>그대로 둔 것</th><td>타이틀 로고, 메뉴 제목, 음성</td></tr>
<tr><th>확인 범위</th><td>에뮬레이터에서 스토리·승리 대사 확인. 라이벌·엔딩 화면과 실기는 확인하지 못했습니다.</td></tr>
<tr><th>제작</th><td>한글 번역 zuneho · 어퍼/MAX/EX 기반 패치 arcadepatches.com</td></tr></table></section>
<footer>게임 ROM 은 포함되지 않습니다. 게임과 그래픽의 권리는 CAPCOM 에 있습니다.</footer>
</main><div id="zoom"><img alt=""></div>
<script>
const drop=document.getElementById('drop'),msg=document.getElementById('msg');
function take(files){
  const names=[...files].map(f=>f.name.toLowerCase()); let hit=0;
  document.querySelectorAll('.game').forEach(g=>{
    const on=names.includes(g.dataset.file); hit+=on;
    g.classList.toggle('on',on); g.querySelectorAll('button').forEach(b=>b.disabled=!on);
    g.querySelector('.state').textContent=on?'알아봤습니다 · 받을 수 있습니다 (시안)':'기다리는 중';
  });
  msg.textContent=hit?hit+'개 판을 알아봤습니다. 시안이라 파일은 만들지 않습니다.':'네 가지 세트 이름과 맞는 파일이 없습니다.';
}
document.getElementById('source').onchange=e=>take(e.target.files);
drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};drop.ondragleave=()=>drop.classList.remove('over');
drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');take(e.dataTransfer.files)};
const z=document.getElementById('zoom');
document.querySelectorAll('main img').forEach(i=>i.onclick=()=>{z.firstChild.src=i.src;z.style.display='grid'});
z.onclick=()=>z.style.display='none';
</script></body></html>
"""
OUT.parent.mkdir(exist_ok=True)
OUT.write_text(page.replace("__TITLE__", title).replace("__FIGS__", figs).replace("__CARDS__", cards), encoding="utf-8")
print(OUT, OUT.stat().st_size)
