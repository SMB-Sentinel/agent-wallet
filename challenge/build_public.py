"""Build only the browser demo, using the original ELF under the Blood runner."""
import hashlib
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
root=here.parent
dest=Path(sys.argv[1])
dest.mkdir(parents=True,exist_ok=True)
if any(dest.iterdir()):
    raise SystemExit('Use an empty output directory')
for src,name in [(root/'bin/gate','gate.bin'),(root/'page/runner.wasm','runner.wasm'),
                 (root/'page/worker.js','worker.js')]:
    (dest/name).write_bytes(src.read_bytes())
for name in ['browser.js','app.js','style.css','vault.svg']:
    (dest/name).write_bytes((here/name).read_bytes())
if hashlib.sha256((dest/'gate.bin').read_bytes()).hexdigest() not in (dest/'browser.js').read_text():
    raise SystemExit('Unexpected gate build')

# Keep the upstream texts with the binaries even when the site is hosted on its own.
with (dest/'licenses.txt').open('wb') as notices:
    notices.write(b'Agent Wallet by SMB Sentinel\n'
                  b'Anthropic, Anomaly and Stripe did not make or endorse this project.\n')
    for title, path in [
        ('Agent Wallet (MIT)', 'LICENSE'),
        ('Rattle (Apache 2.0)', 'third_party/rattle/LICENSE'),
        ('Rattle NOTICE', 'third_party/rattle/NOTICE'),
        ('Blood (MIT)', 'third_party/blood/LICENSE'),
    ]:
        notices.write(f'\n--- {title} ---\n\n'.encode())
        notices.write((root/path).read_bytes())

s=(here/'index.html').read_text().replace('href="/style.css"', 'href="./style.css"').replace('src="/vault.svg"', 'src="./vault.svg"')
s=s.replace('<script defer src="/app.js">','<script defer src="./browser.js"></script><script defer src="./app.js">')
s=s.replace('USD and supplier pauses are Python checks.', 'USD and supplier pauses are browser checks. The Blood emulator runs the original Rattle executable locally.')
s=s.replace('The transactional ledger belongs to this browser session.','This practice ledger lives in this tab and can be edited by its user. It is not a trusted score.')
s=s.replace('RATTLE &nbsp; + &nbsp; BLOOD PROJECT',
            '<a href="./licenses.txt" target="_blank" rel="noopener noreferrer">Licenses and notices</a> · '
            '<a href="https://github.com/SMB-Sentinel/agent-wallet" target="_blank" rel="noopener noreferrer">View source on GitHub ↗</a>')
s=s.replace('<title>', '''<meta name="description" content="Challenge a $100 mock wallet with six spending tests. The real Rattle gate runs in your browser through Blood.">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>''')
(dest/'index.html').write_text(s)
