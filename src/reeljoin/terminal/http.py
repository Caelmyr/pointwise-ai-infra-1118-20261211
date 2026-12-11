"""Serve clip and receipt resources on the editing workstation."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
from urllib.parse import parse_qsl, urlsplit

from reeljoin.ingest import MAX_DOCUMENT, decode

from .contracts import GET, POST
from .service import issue


def endpoint(target):
    uri = urlsplit(target)
    if uri.path.count('/') != 1:
        raise ValueError('select one named editing route')
    data = {}
    for key, value in parse_qsl(uri.query, max_num_fields=12, keep_blank_values=True):
        if key in data:
            raise ValueError(f'repeated query key {key}')
        data[key] = int(value) if key in ('after', 'limit', 'start', 'end') else value
    return uri.path[1:], data


def handler(path):
    class Desk(BaseHTTPRequestHandler):
        def log_message(self, _format, *args):
            pass

        def send_json(self, value, status):
            raw = json.dumps(value, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def process(self, method):
            try:
                route, fields = endpoint(self.path)
                if route not in (GET if method == 'GET' else POST):
                    self.send_json({'error': 'route does not exist for this request'}, 404)
                    return
                if method == 'POST':
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= MAX_DOCUMENT:
                        raise ValueError('request body has invalid length')
                    fields = decode(self.rfile.read(length).decode('utf-8'))
                result = issue(path, route, fields)
            except KeyError:
                self.send_json({'error': 'unknown reel, reader, edition, or receipt'}, 404)
            except (ValueError, TypeError) as error:
                self.send_json({'error': str(error)}, 400)
            except (OSError, sqlite3.Error):
                self.send_json({'error': 'archive temporarily unavailable'}, 503)
            else:
                self.send_json(result, 200)

        def do_GET(self):
            self.process('GET')

        def do_POST(self):
            self.process('POST')
    return Desk


def server(path, host, port):
    return ThreadingHTTPServer((host, port), handler(path))
