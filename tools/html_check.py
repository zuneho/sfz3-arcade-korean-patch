"""HTML 패처를 창 없는 Edge/Chrome 에서 실제로 돌려, 내려받게 되는 파일을 가져온다.

배포할 HTML 에 시험용 스크립트만 덧붙인다. 파일 선택 → 패치 → 다운로드 링크까지
사용자와 같은 코드 경로를 지난다. 127.0.0.1 에서 열고, 임시 프로필을 쓴다.
file:// 로 직접 여는 경우는 여기서 확인하지 않는다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HARNESS = """<script>
(async () => {
  const send = (query, body) => fetch('/result?' + new URLSearchParams(query), { method: 'POST', body });
  try {
    const names = __NAMES__, dt = new DataTransfer();
    for (let i = 0; i < names.length; i++)
      dt.items.add(new File([await (await fetch('/source/' + i)).blob()], names[i]));
    const input = document.getElementById('source');
    input.files = dt.files;
    input.dispatchEvent(new Event('change'));
    const msg = document.getElementById('msg');
    while (!msg.dataset.done) await new Promise(r => setTimeout(r, 50));
    const states = [...document.querySelectorAll('.game .state')].map(s => s.textContent);
    if (msg.dataset.done !== String(names.length) || document.querySelector('.state.warn, .state.bad'))
      return send({ ok: '0', msg: msg.textContent + ' ' + states.join(' / ') });
    for (const card of document.querySelectorAll('.game')) {
      const set = card.dataset.file.slice(0, -4);
      for (const [kind, sel] of [['rom', 'a.dl'], ['ips', 'a.ips']]) {
        const link = card.querySelector(sel);
        while (!link.href) await new Promise(r => setTimeout(r, 50));
        await fetch('/file?' + new URLSearchParams({ key: set + '/' + kind }), { method: 'POST', body: await (await fetch(link.href)).blob() });
      }
    }
    await send({ ok: '1', msg: msg.textContent });
  } catch (e) { send({ ok: '0', msg: String(e) }); }
})();
</script>
"""


def find_browser() -> str:
    env = os.environ.get("PATCH_BROWSER")
    if env:
        return env
    for base in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            path = Path(os.environ.get(base, "_none_")) / rel
            if path.is_file():
                return str(path)
    for name in ("chromium", "chromium-browser", "google-chrome", "microsoft-edge"):
        if shutil.which(name):
            return shutil.which(name)
    raise RuntimeError("Edge/Chrome 을 찾지 못했다. 환경변수 PATCH_BROWSER 에 실행 파일 경로를 지정한다.")


def run_html(html_path: Path, sources: list[Path], timeout: int = 180) -> dict:
    """반환: {"ok": bool, "msg": 화면 문구, "files": {"<세트>/rom"|"<세트>/ips": zip bytes}}"""
    names = json.dumps([s.name for s in sources]).replace("<", "\\u003c")
    page = html_path.read_text(encoding="utf-8")
    head, sep, tail = page.rpartition("</body>")
    if not sep:
        raise RuntimeError("HTML 에 </body> 가 없다")
    page_bytes = (head + HARNESS.replace("__NAMES__", names) + sep + tail).encode("utf-8")
    result: dict = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body: bytes, mime: str):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(page_bytes, "text/html; charset=utf-8")
            elif self.path.startswith("/source/"):
                self.reply(sources[int(self.path.rsplit("/", 1)[1])].read_bytes(), "application/octet-stream")
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path.startswith("/file?"):
                key = parse_qs(urlsplit(self.path).query)["key"][0]
                result.setdefault("files", {})[key] = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                return self.reply(b"", "text/plain")
            query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query, keep_blank_values=True).items()}
            result.update(query, ok=query.get("ok") == "1",
                          data=self.rfile.read(int(self.headers.get("Content-Length", 0))))
            self.reply(b"", "text/plain")
            done.set()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    profile = tempfile.mkdtemp(prefix="patch-html-check-")
    proc = None
    try:
        proc = subprocess.Popen(
            [find_browser(), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", "--disable-sync", "--disable-background-networking",
             f"--user-data-dir={profile}", f"http://127.0.0.1:{server.server_port}/"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not done.wait(timeout):
            raise RuntimeError(f"HTML 패처가 {timeout}초 안에 끝나지 않았다")
    finally:
        if proc:  # 여기서 띄운 브라우저와 그 자식만 끝낸다
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            else:
                proc.kill()
            proc.wait(timeout=30)
        server.shutdown()
        server.server_close()
        for _ in range(20):
            shutil.rmtree(profile, ignore_errors=True)
            if not os.path.exists(profile):
                break
            time.sleep(0.25)
    return result
