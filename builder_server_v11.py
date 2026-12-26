"""Loopback only. A single writer owns the local revision file."""
import json
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from builder_v11 import ROOT, definitions, evaluate, compare
from barbarian import Barbarian
from manager import Store

CLASSES = {Barbarian.key: Barbarian}


def calculate(c, data):
    plugin = CLASSES.get(c['class'])
    return evaluate(c, c['scenario'], data, plugin() if plugin else None)


class Handler(BaseHTTPRequestHandler):
    def send(self, status, value, html=False):
        raw = value if html else json.dumps(value, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', ('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        host = '127.0.0.1:'+str(self.server.server_port)
        return self.headers.get('Host') == host and self.headers.get('Origin') in (None, 'http://'+host)

    def do_GET(self):
        if not self.allowed():
            return self.send(403, 'Local origin required')
        if self.path == '/':
            return self.send(200, (ROOT/'builder_v11.html').read_bytes(), True)
        if self.path == '/catalog':
            return self.send(200, dict(rows=self.server.store.history(), classes=self.server.data['classes']))
        self.send(404, 'Unknown path')

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != 'application/json':
            return self.send(403, 'Local JSON required')
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 1024*1024:
                raise ValueError('Invalid request size')
            body = json.loads(self.rfile.read(size))
            c = body['draft']
            result = calculate(c, self.server.data)
            if self.path == '/evaluate':
                if body.get('before'):
                    try:
                        result['changes'] = compare(calculate(body['before'], self.server.data), result)
                    except ValueError as e:
                        result['comparison_hold'] = str(e)
                return self.send(200, result)
            if self.path in ('/save', '/copy', '/new'):
                if not c['name'].strip() or not c['class'].strip():
                    raise ValueError('Enter a name and class')
                return self.send(200, self.server.store.save(c, self.path[1:]))
            self.send(404, 'Unknown action')
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError, IndexError) as e:
            self.send(400, str(e))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    options = parser.parse_args()
    with HTTPServer(('127.0.0.1', options.port), Handler) as server:
        server.data = definitions()
        server.store = Store(ROOT/'.local', json.loads((ROOT/'characters.json').read_text()))
        print(f'http://127.0.0.1:{server.server_port}/', flush=True)
        server.serve_forever()
