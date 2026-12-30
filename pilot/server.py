"""Loopback-only demonstration of the authenticated mock wallet API."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import sqlite3

from pilot.engine import Wallet
from pilot.store import ROLES, encode

STATIC = Path(__file__).with_name('ui')
ASSETS = {
    '/': ('index.html', 'text/html'),
    '/style.css': ('style.css', 'text/css'),
    '/app.js': ('app.js', 'text/javascript'),
}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Use each JSON field only once.')
        result[key] = value
    return result


def initialize_sample(directory):
    directory.mkdir(mode=0o700)
    accounts = {role: (role, token_urlsafe(20)) for role in sorted(ROLES)}
    wallet = Wallet.create(directory / 'wallet.sqlite3', accounts)
    path = directory / 'demo-accounts.json'
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='utf8') as file:
        json.dump({name: password for name, (_, password) in accounts.items()}, file, indent=2)
        file.write('\n')
    return wallet


def open_sample(directory):
    return Wallet(directory / 'wallet.sqlite3') if directory.exists() else initialize_sample(directory)


class Handler(BaseHTTPRequestHandler):
    def send(self, code, content, media_type='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', media_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, code, value):
        self.send(code, encode(value).encode('ascii'))

    def valid_origin(self):
        host = self.headers.get('Host')
        address = f'127.0.0.1:{self.server.server_port}'
        origin = self.headers.get('Origin')
        return host == address and origin in (None, f'http://{address}')

    def token(self):
        method, _, value = self.headers.get('Authorization', '').partition(' ')
        return value if method == 'Bearer' else None

    def data(self):
        if (self.headers.get_content_type() != 'application/json'
                or self.headers.get('Transfer-Encoding') is not None
                or len(self.headers.get_all('Content-Length', [])) != 1):
            raise ValueError('Send one JSON request body.')
        length = int(self.headers['Content-Length'])
        if not 1 <= length <= 32768:
            raise ValueError('Send a JSON body of at most 32 KiB.')
        value = json.loads(self.rfile.read(length).decode('utf8'), object_pairs_hook=unique_object)
        if type(value) is not dict:
            raise ValueError('Send a JSON object.')
        return value

    def do_GET(self):
        if not self.valid_origin():
            self.send_json(403, {'error': 'Open the printed loopback URL.'})
            return
        try:
            if self.path in ASSETS:
                name, media = ASSETS[self.path]
                self.send(200, (STATIC / name).read_bytes(), media)
            elif self.path == '/api/status':
                self.send_json(200, self.server.wallet.status(self.token()))
            else:
                self.send_json(404, {'error': 'Page unavailable.'})
        except PermissionError as error:
            self.send_json(401, {'error': str(error)})
        except (sqlite3.Error, RuntimeError, OSError, ValueError, KeyError):
            self.send_json(503, {'error': 'The wallet could not verify its local data.'})

    def do_POST(self):
        if not self.valid_origin():
            self.send_json(403, {'error': 'Open the printed loopback URL.'})
            return
        try:
            data = self.data()
        except (OSError, ValueError, RecursionError):
            self.send_json(400, {'error': 'Send a valid JSON object within the request limit.'})
            return
        wallet = self.server.wallet
        try:
            if self.path == '/api/login':
                self.send_json(200, {'token': wallet.login(data.get('username'), data.get('password'))})
            elif self.path == '/api/logout':
                wallet.logout(self.token())
                self.send_json(200, {'signed_out': True})
            elif self.path == '/api/action':
                self.send_json(200, wallet.act(self.token(), data.get('key'), data.get('operation'),
                                                data.get('payload')))
            else:
                self.send_json(404, {'error': 'Action unavailable.'})
        except PermissionError as error:
            self.send_json(401, {'error': str(error)})
        except (sqlite3.Error, RuntimeError, OSError, ValueError, KeyError):
            self.send_json(503, {'error': 'The wallet could not verify its local data.'})


def make_server(wallet, port):
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.wallet = wallet
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True, help='Private demo data directory')
    parser.add_argument('--port', type=int, default=3040)
    args = parser.parse_args()
    # The demo creates a wallet only when the requested directory is new.
    wallet = open_sample(args.data)
    with make_server(wallet, args.port) as server:
        print(f'Agent Wallet demo at http://127.0.0.1:{server.server_port}', flush=True)
        print(f'Import the private demo account file from {args.data.resolve() / "demo-accounts.json"}',
              flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
