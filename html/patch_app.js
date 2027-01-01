// 넣은 ZIP 이 어느 판인지 안의 파일 CRC 로 알아보고, 판마다 따로 패치한다.
const DATA = JSON.parse(document.getElementById('patch-data').textContent);
const $ = id => document.getElementById(id);
const card = set => document.querySelector('.game[data-file="' + set + '.zip"]');
const urls = [];
let turn = 0;

function state(set, text, kind) {
  const s = card(set).querySelector('.state');
  s.textContent = text;
  s.className = 'state ' + (kind || '');
}

function identify(files, fileName) {
  let best = null;
  for (const g of DATA.sets) {
    const found = g.files.filter(t => files.has(t.name));
    if (found.length !== g.files.length) continue;
    const score = found.filter(t => hex(crc32(files.get(t.name))) === t.crc).length;
    const named = fileName.toLowerCase() === g.set + '.zip';
    if (!score && !named) continue;
    const rank = score * 2 + (named ? 1 : 0);
    if (!best || rank > best.rank) best = { g, rank };
  }
  return best && best.g;
}

async function patchSet(g, files) {
  const warnings = [];
  for (const t of g.files) {
    const source = files.get(t.name);
    if (source.length !== t.size) throw new Error(t.name + ': 크기가 다릅니다. 다른 판의 ROM 입니다.');
    const match = hex(crc32(source)) === t.crc;
    if (!match) warnings.push(t.name);
    const result = applyIps(source, Uint8Array.from(atob(t.ips), c => c.charCodeAt(0)));
    if (match && hex(crc32(result)) !== t.newcrc) throw new Error(t.name + ': 패치 결과 검사에 실패했습니다.');
    files.set(t.name, result);
  }
  return { blob: await writeZip(files), warnings };
}

function reset() {
  urls.splice(0).forEach(u => URL.revokeObjectURL(u));
  for (const g of DATA.sets) {
    card(g.set).classList.remove('on');
    card(g.set).querySelector('a.dl').removeAttribute('href');
    state(g.set, '기다리는 중');
  }
}

async function run(inputs) {
  const mine = ++turn;
  reset();
  const msg = $('msg'), problems = [];
  delete msg.dataset.done;
  msg.textContent = inputs.length ? '패치하는 중...' : '';
  let done = 0;
  for (const input of inputs) {
    try {
      const files = new Map(await readZip(await input.arrayBuffer()));
      if (mine !== turn) return;
      const g = identify(files, input.name);
      if (!g) throw new Error('대상 판이 아닙니다.');
      card(g.set).classList.add('on');
      state(g.set, '패치하는 중...');
      try {
        const { blob, warnings } = await patchSet(g, files);
        if (mine !== turn) return;
        const url = URL.createObjectURL(blob);
        urls.push(url);
        const link = card(g.set).querySelector('a.dl');
        link.href = url;
        link.download = g.set + '.zip';
        state(g.set, warnings.length ? '원본 CRC 가 기준과 다른 파일이 있습니다(' + warnings.join(', ') + '). 정상 동작을 보장하지 않습니다.'
          : '완료. 아래 버튼으로 받으세요.', warnings.length ? 'warn' : '');
        done++;
      } catch (e) { state(g.set, e.message, 'bad'); }
    } catch (e) { problems.push(input.name + ': ' + e.message); }
  }
  if (mine !== turn || !inputs.length) return;
  msg.textContent = [done + '개 판을 패치했습니다.', ...problems].join(' ');
  msg.dataset.done = String(done);
}

$('source').addEventListener('change', e => run([...e.target.files]));
$('drop').addEventListener('dragover', e => { e.preventDefault(); $('drop').classList.add('over'); });
$('drop').addEventListener('dragleave', () => $('drop').classList.remove('over'));
$('drop').addEventListener('drop', e => { e.preventDefault(); $('drop').classList.remove('over'); run([...e.dataTransfer.files]); });
// 판별 IPS 묶음은 릴리즈에 첨부한 IPS zip 과 같은 내용이다. 원본 없이 받을 수 있다.
(async () => {
  for (const g of DATA.sets) {
    const files = new Map([['README.txt', new TextEncoder().encode(g.readme)]]);
    for (const t of g.files) files.set('ips/' + t.name + '.ips', Uint8Array.from(atob(t.ips), c => c.charCodeAt(0)));
    const link = card(g.set).querySelector('a.ips');
    link.href = URL.createObjectURL(await writeZip(files));
    link.download = g.ipsName;
  }
})();
const zoom = $('zoom');
document.querySelectorAll('main img').forEach(i => i.addEventListener('click', () => { zoom.firstChild.src = i.src; zoom.style.display = 'grid'; }));
zoom.addEventListener('click', () => { zoom.style.display = 'none'; });
