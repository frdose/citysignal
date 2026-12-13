"""Good Morning, New York! - local web server (Python standard library only).

Run from the CivicPulse_AI folder:
    python -m newsletter.server                 # builds today's edition, then serves http://localhost:8765
    python -m newsletter.server --port 9000 --no-build

What it does
* Serves newsletter/site/ (the newsletter at /, Theme Studio at /studio.html).
* Rebuilds the data edition at start-up and when the New York date changes (so each morning has a new edition).
* Theme Studio endpoints (need the admin token):
    POST /api/theme-config   publish the theme configuration (writes site/data/theme_config.json, keeps a backup)
    POST /api/assets         upload a decorative image (PNG, JPEG, GIF, WEBP or SVG; max 2 MB) to site/assets/uploads/
    GET  /api/status         edition date, data period, whether an admin token is configured
  The token is read from NEWSLETTER_ADMIN_TOKEN. If it is not set, a random token is generated and printed at start-up.

Nothing here writes outside newsletter/site/data/ and newsletter/site/assets/uploads/.
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import threading
from datetime import datetime, timezone
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SITE = Path(__file__).resolve().parent / 'site'
DATA = SITE / 'data'
UPLOADS = SITE / 'assets' / 'uploads'
CONFIG = DATA / 'theme_config.json'
MAX_UPLOAD = 2 * 1024 * 1024
MAX_CONFIG = 512 * 1024
IMAGE_TYPES = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif', 'image/webp': '.webp', 'image/svg+xml': '.svg'}
SVG_FORBIDDEN = re.compile(rb'<script|on[a-z]+\s*=|javascript:|<foreignObject', re.I)
_lock = threading.Lock()


def ny_today():
    from newsletter.edition import cd_zone
    return datetime.now(cd_zone()).date()


class EditionKeeper:
    """Rebuilds edition.json when the New York date changes."""

    def __init__(self, enabled):
        self.enabled, self.built_for, self.error = enabled, None, None

    def ensure(self):
        if not self.enabled:
            return
        today = ny_today()
        if self.built_for == today:
            return
        with _lock:
            if self.built_for == today:
                return
            try:
                from newsletter.build_edition import build
                build(today)
                self.built_for, self.error = today, None
                print(f'[newsletter] edition built for {today}')
            except Exception as exc:  # keep serving the last edition
                self.error = str(exc)
                self.built_for = today
                print(f'[newsletter] edition build failed, serving the previous edition: {exc}', file=sys.stderr)


def validate_config(cfg):
    if not isinstance(cfg, dict):
        raise ValueError('config must be a JSON object')
    for key in ('schedule', 'custom_themes', 'assets', 'disabled_occasions'):
        if key in cfg and not isinstance(cfg[key], list):
            raise ValueError(f'{key} must be a list')
    for key in ('effects', 'theme_overrides', 'hijri_adjust', 'occasion_overrides', 'day_choices'):
        if key in cfg and not isinstance(cfg[key], dict):
            raise ValueError(f'{key} must be an object')
    date = re.compile(r'^\d{4}-\d{2}-\d{2}$')
    for s in cfg.get('schedule', []):
        if not (isinstance(s, dict) and s.get('theme') and date.match(str(s.get('start', ''))) and date.match(str(s.get('end') or s.get('start')))):
            raise ValueError('each schedule entry needs theme, start and end dates (YYYY-MM-DD)')
    for c in cfg.get('custom_themes', []):
        if not (isinstance(c, dict) and re.match(r'^[a-z0-9-]{2,40}$', str(c.get('id', ''))) and c.get('name')):
            raise ValueError('each custom theme needs an id (a-z, 0-9, -) and a name')
    return cfg


class Handler(SimpleHTTPRequestHandler):
    keeper: EditionKeeper = None
    token: str = ''

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store' if self.path.startswith(('/data/', '/api/')) else 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    def do_GET(self):
        if self.path.split('?')[0] in ('/', '/index.html', '/data/edition.json'):
            self.keeper.ensure()
        if self.path.startswith('/api/status'):
            meta = {}
            try:
                meta = json.loads((DATA / 'edition.json').read_text(encoding='utf-8'))['meta']
            except (OSError, ValueError, KeyError):
                pass
            return self._json({'edition_date': meta.get('edition_date'), 'data_through': meta.get('data_through_label'),
                               'build_error': self.keeper.error, 'publishing': True})
        return super().do_GET()

    def do_POST(self):
        if not self._authorised():
            return self._json({'error': 'Admin token missing or wrong.'}, HTTPStatus.UNAUTHORIZED)
        length = int(self.headers.get('Content-Length') or 0)
        if self.path == '/api/theme-config':
            if length > MAX_CONFIG:
                return self._json({'error': 'Config too large.'}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            try:
                cfg = validate_config(json.loads(self.rfile.read(length) or b'{}'))
            except ValueError as exc:
                return self._json({'error': f'Not published: {exc}'}, HTTPStatus.BAD_REQUEST)
            cfg['published_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
            with _lock:
                DATA.mkdir(parents=True, exist_ok=True)
                if CONFIG.exists():
                    backups = DATA / 'theme_config_history'
                    backups.mkdir(exist_ok=True)
                    shutil.copy2(CONFIG, backups / f'theme_config_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json')
                tmp = CONFIG.with_suffix('.tmp')
                tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
                tmp.replace(CONFIG)
            return self._json({'ok': True, 'published_at': cfg['published_at']})
        if self.path == '/api/assets':
            if length > MAX_UPLOAD * 1.4:
                return self._json({'error': 'Image too large (max 2 MB).'}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            try:
                body = json.loads(self.rfile.read(length))
                header, payload = body['data'].split(',', 1)
                mime = header.split(':')[1].split(';')[0]
                raw = base64.b64decode(payload, validate=True)
            except (ValueError, KeyError, IndexError):
                return self._json({'error': 'Send {"name": ..., "data": "data:image/...;base64,..."}'}, HTTPStatus.BAD_REQUEST)
            if mime not in IMAGE_TYPES or len(raw) > MAX_UPLOAD:
                return self._json({'error': 'Only PNG, JPEG, GIF, WEBP or SVG images up to 2 MB.'}, HTTPStatus.BAD_REQUEST)
            if mime == 'image/svg+xml' and SVG_FORBIDDEN.search(raw):
                return self._json({'error': 'SVG files with scripts or event handlers are not accepted.'}, HTTPStatus.BAD_REQUEST)
            stem = re.sub(r'[^a-z0-9-]+', '-', Path(str(body.get('name', 'asset'))).stem.lower()).strip('-')[:40] or 'asset'
            UPLOADS.mkdir(parents=True, exist_ok=True)
            path = UPLOADS / f'{stem}-{secrets.token_hex(3)}{IMAGE_TYPES[mime]}'
            path.write_bytes(raw)
            return self._json({'ok': True, 'url': f'assets/uploads/{path.name}', 'name': stem})
        return self._json({'error': 'Unknown endpoint'}, HTTPStatus.NOT_FOUND)

    def _authorised(self):
        given = self.headers.get('X-Admin-Token', '')
        return bool(self.token) and hmac.compare_digest(given, self.token)

    def _json(self, obj, status=HTTPStatus.OK):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):  # quieter console
        if '/api/' in (args[0] if args else ''):
            super().log_message(fmt, *args)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Serve Good Morning, New York!')
    parser.add_argument('--port', type=int, default=int(os.environ.get('NEWSLETTER_PORT', 8765)))
    parser.add_argument('--host', default=os.environ.get('NEWSLETTER_HOST', '127.0.0.1'))
    parser.add_argument('--no-build', action='store_true', help='Serve the existing edition.json without rebuilding')
    args = parser.parse_args(argv)
    token = os.environ.get('NEWSLETTER_ADMIN_TOKEN') or secrets.token_urlsafe(12)
    Handler.keeper = EditionKeeper(not args.no_build)
    Handler.token = token
    Handler.keeper.ensure()
    server = ThreadingHTTPServer((args.host, args.port), partial(Handler, directory=str(SITE)))
    print(f'Good Morning, New York!  http://{args.host}:{args.port}/')
    print(f'Theme Studio            http://{args.host}:{args.port}/studio.html')
    if not os.environ.get('NEWSLETTER_ADMIN_TOKEN'):
        print(f'Admin token (this session): {token}   (set NEWSLETTER_ADMIN_TOKEN to keep a fixed one)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
