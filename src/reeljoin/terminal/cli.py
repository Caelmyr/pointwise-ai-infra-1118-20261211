"""Offline reading, batch preview and desk server commands."""
import argparse
import json
import sqlite3

from reeljoin.ingest import decode, read

from .contracts import GET, LOCAL, POST
from .http import server
from .service import issue


def main(argv=None):
    parser = argparse.ArgumentParser(description='ReelJoin archive editing desk')
    parser.add_argument('--db', default='reels.sqlite3')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=22860)
    parser.add_argument('verb', choices=GET + POST + LOCAL + ('serve',))
    parser.add_argument('payload', nargs='?', default='{}')
    args = parser.parse_args(argv)
    try:
        if args.verb == 'serve':
            with server(args.db, args.host, args.port) as service:
                service.serve_forever()
            return 0
        data = read(args.payload[1:]) if args.payload.startswith('@') else decode(args.payload)
        result = issue(args.db, args.verb, data)
    except (KeyError, OSError, TypeError, ValueError, sqlite3.Error) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False))
        return 1
    except KeyboardInterrupt:
        return 0
    print(json.dumps(result, ensure_ascii=False))
    return 0
