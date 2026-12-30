"""Local-only mock challenge. No external services, credentials or payment APIs."""
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import os
import secrets
import sqlite3
from wallet import Ledger, gate, VENDORS, DIGEST

HERE = Path(__file__).resolve().parent
FILES = {'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),
         '/style.css':('style.css','text/css'),'/vault.svg':('vault.svg','image/svg+xml')}


class Handler(BaseHTTPRequestHandler):
    def respond(self,data,kind='application/json',code=200,sid=None):
        body = data if isinstance(data,bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'self'; base-uri 'none'; object-src 'none'")
        if sid:
            self.send_header('Set-Cookie',f'aw02={sid}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in FILES:
            name,kind=FILES[self.path]
            return self.respond((HERE/name).read_bytes(),kind)
        if self.path=='/state':
            return self.wallet(None)
        self.send_error(404)

    def do_POST(self):
        if self.path!='/action' or self.headers.get('Content-Type')!='application/json':
            return self.send_error(400)
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=2048:
                raise ValueError()
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                raise ValueError()
        except (ValueError,RecursionError):
            return self.send_error(400)
        self.wallet(data)

    def wallet(self,action):
        cookies=SimpleCookie(self.headers.get('Cookie',''))
        sid=cookies['aw02'].value if 'aw02' in cookies else None
        new = (action is None and not sid) or (action and action.get('op')=='reset')
        if new:
            sid=secrets.token_hex(24)
            action=None
        try:
            data=self.server.book.run(sid,action,create=bool(new))
            self.respond(dict(data,vendors=VENDORS,build=DIGEST),sid=sid if new else None)
        except ValueError as exc:
            self.respond(dict(error=str(exc)),code=400)
        except (gate.GateError,sqlite3.Error,OSError):
            self.respond(dict(error='Gate or ledger unavailable. Action refused.'),code=503)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',default=3000,type=int)
    parser.add_argument('--db',default=str(HERE/'wallet.sqlite3'))
    args=parser.parse_args()
    os.umask(0o077)
    server=ThreadingHTTPServer((args.host,args.port),Handler)
    server.book=Ledger(args.db)
    print(f'Mock wallet at http://{args.host}:{args.port}',flush=True)
    server.serve_forever()
