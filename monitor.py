"""FM Sentinela • dois canais simultâneos • Ethernet."""
import argparse
import base64
import copy
import datetime as dt
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import ssl
import subprocess
import threading
import time
import urllib.request

import radio
import appliance

ROOT = Path(__file__).resolve().parent
LABELS = dict(audio='Áudio baixo', rf='RF baixa', pilot='Piloto baixo', rds='Energia RDS baixa')
STATIONS = [('Classic Pan', 88.3), ('Jovem Pan', 91.1)]
MINIMUM = dict(audio=-65, rf=-85, pilot=-65, rds=-75)
MAXIMUM = dict(audio=0, rf=0, pilot=-10, rds=-15)


def validate(rows):
    if not isinstance(rows, list) or len(rows) != 2:
        raise ValueError('São necessários dois receptores')
    for p, station in zip(rows, STATIONS):
        if not isinstance(p, dict) or (p.get('name'), p.get('mhz')) != station:
            raise ValueError('Emissora inválida')
        if not isinstance(p.get('device'), str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', p['device']):
            raise ValueError('Dispositivo inválido')
        if type(p.get('gain')) not in (float, int) or not .9 <= p['gain'] <= 49.6:
            raise ValueError('Ganho inválido')
        for key in ['limits', 'delays']:
            if not isinstance(p.get(key), dict) or p[key].keys() != LABELS.keys():
                raise ValueError('Parâmetros incompletos')
        for k in LABELS:
            level, delay = p['limits'][k], p['delays'][k]
            if type(level) is not int or not MINIMUM[k] <= level <= MAXIMUM[k]:
                raise ValueError('Limite inválido')
            if type(delay) is not int or not 1 <= delay <= 300:
                raise ValueError('Tempo inválido')
    if rows[0]['device'] == rows[1]['device']:
        raise ValueError('Use dispositivos diferentes')
    return rows


def stamp():
    return dt.datetime.now().astimezone().strftime('%d/%m %H:%M:%S')


def unit(k):
    return 'dBFS' if k == 'rf' else 'dBr'


class Channel:
    def __init__(self, p, notify):
        self.p = p
        self.notify = notify
        self.m = None
        self.at = None
        self.error = None
        self.active = {}
        self.reset()

    def reset(self):
        self.below = dict.fromkeys(LABELS, 0)
        self.good = dict.fromkeys(LABELS, 0)
        self.silent = 0

    def event(self, text):
        self.notify(f"{stamp()} · {self.p['name']} {self.p['mhz']} MHz\n{text}")

    def fault(self, text):
        self.reset()
        self.m = None
        self.at = stamp()
        if self.error != text:
            self.event('Receptor · ' + text)
        self.error = text

    def update(self, m):
        if m['clip'] >= .1:
            self.fault('Possível saturação do conversor')
            return
        if self.error:
            self.event('Receptor · leituras retomadas')
        self.error = None
        self.m = m
        self.at = stamp()
        for k in ('rf', 'audio', 'pilot', 'rds'):
            if k != 'rf' and (m['rf'] < self.p['limits']['rf'] or 'rf' in self.active):
                self.below[k] = self.good[k] = 0
                self.silent = 0
                continue
            limit, seconds = self.p['limits'][k], self.p['delays'][k]
            value = m[k]
            low = value < limit
            self.below[k] = self.below[k]+radio.STEP if low else 0
            self.good[k] = self.good[k]+radio.STEP if value >= limit+1 else 0
            if k == 'audio':
                self.silent = self.silent+radio.STEP if low and value <= -50 else 0
            reading = f'{value:.1f} {unit(k)} · limite {limit} {unit(k)}'
            if k not in self.active and self.below[k] >= seconds:
                label = 'Possível silêncio em L+R' if k == 'audio' and self.silent >= seconds else LABELS[k]
                self.active[k] = label
                self.event(f'ALERTA · {label} por {seconds} s\n{reading}')
            elif k in self.active and self.good[k] >= 2:
                self.event(f'NORMALIZADO · {self.active.pop(k)}\n{reading}')
            elif k == 'audio' and self.active.get(k) == LABELS[k] and self.silent >= seconds:
                self.active[k] = 'Possível silêncio em L+R'
                self.event(f'ALERTA · Possível silêncio em L+R por {seconds} s\n{reading}')

    def state(self):
        return dict(m=self.m, at=self.at, error=self.error, active=self.active, below=self.below)


class Monitor:
    def __init__(self, rows, emit, live=False, config=None):
        self.lock = threading.RLock()
        self.log = []
        self.config = config
        self.live = live
        self.emit = emit
        self.rows = validate(rows)
        self.channels = [Channel(p, self.note) for p in rows]

    def note(self, body):
        if not self.live:
            body = 'SIMULAÇÃO · ' + body
        self.log = [body] + self.log[:49]
        try:
            self.emit(body)
        except (OSError, sqlite3.Error) as exc:
            print('Falha ao armazenar aviso', type(exc).__name__, body, flush=True)

    def state(self):
        with self.lock:
            return copy.deepcopy(dict(live=self.live, rows=self.rows, log=self.log,
                                       channels=[c.state() for c in self.channels]))

    def save(self, changes):
        with self.lock:
            if not isinstance(changes, list) or len(changes) != 2:
                raise ValueError('Dois presets necessários')
            candidate = copy.deepcopy(self.rows)
            for p, change in zip(candidate, changes):
                if not isinstance(change, dict) or set(change) != {'limits','delays'}:
                    raise ValueError('Dados inválidos')
                p.update(change)
            validate(candidate)
            if self.config:
                tmp = self.config.with_suffix('.tmp')
                tmp.write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding='utf8')
                tmp.replace(self.config)
            for c, new in zip(self.channels, candidate):
                for k in LABELS:
                    if any(c.p[key][k] != new[key][k] for key in ('limits','delays')):
                        c.below[k] = c.good[k] = 0
                        if k == 'audio':
                            c.silent = 0
                c.p = new
            self.rows = candidate

    def command(self, text):
        if text not in ('/status','/ultimo'):
            return '/status · leituras simultâneas\n/ultimo · últimas leituras'
        with self.lock:
            lines = ['FM Sentinela' if self.live else 'FM Sentinela · SIMULAÇÃO']
            for c in self.channels:
                lines.append(f"\n{c.p['name']} · {c.p['mhz']} MHz · {c.at or 'iniciando'}")
                if c.m is None:
                    lines.append(c.error or 'Aguardando aquisição')
                    continue
                for k, label in zip(LABELS, ('Áudio', 'RF', 'Piloto', 'RDS estimado')):
                    if k != 'rf' and (c.below['rf'] or 'rf' in c.active):
                        lines.append(label+' · leitura suspensa')
                        continue
                    state = c.active.get(k, '')
                    if not state and c.below[k]:
                        state = f"{c.below[k]:g}/{c.p['delays'][k]} s"
                    lines.append(f'{label} {c.m[k]:.1f} {unit(k)} {state}'.rstrip())
            return '\n'.join(lines)


def worker(monitor, i):
    c = monitor.channels[i]
    if not monitor.live:
        m = radio.inspect(radio.synthetic())
        while True:
            with monitor.lock:
                c.update(m)
            time.sleep(radio.STEP)
    while True:
        try:
            for m in radio.stream(c.p):
                with monitor.lock:
                    c.update(m)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            with monitor.lock:
                c.fault('Sem leitura do SDR · ' + type(exc).__name__)
            time.sleep(3)


class Queue:
    """Somente o processo local usa a base. Uma conexão por transação."""
    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT)')

    def put(self, body):
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT INTO outbox(body) VALUES (?)', (body,))
            db.execute('DELETE FROM outbox WHERE id <= (SELECT max(id)-500 FROM outbox)')

    def flush(self, send):
        with sqlite3.connect(self.path) as db:
            for idx, body in db.execute('SELECT id,body FROM outbox ORDER BY id LIMIT 5').fetchall():
                send(body)
                db.execute('DELETE FROM outbox WHERE id=?', (idx,))
                db.commit()


def telegram(monitor, queue, token, owner):
    def api(method, **data):
        req = urllib.request.Request('https://api.telegram.org/bot' + token + '/' + method,
                                     json.dumps(data).encode(), {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=12) as r:
            result = json.load(r)
        if not result.get('ok'):
            raise IOError('Telegram indisponível')
        return result['result']

    offset = 0
    while True:
        try:
            queue.flush(lambda text: api('sendMessage', chat_id=owner, text=text))
            updates = api('getUpdates', offset=offset, timeout=4, allowed_updates=['message'])
            for u in updates:
                offset = u['update_id'] + 1
                msg = u.get('message', {})
                if (msg.get('chat', {}).get('id') == owner and
                        msg.get('from', {}).get('id') == owner and
                        msg.get('chat', {}).get('type') == 'private' and
                        msg.get('text', '').startswith('/')):
                    queue.put(monitor.command(msg['text'].split()[0].split('@')[0]))
        except Exception as exc:
            # Nunca registrar a URL, que contém o token.
            print('Telegram indisponível:', type(exc).__name__, flush=True)
            time.sleep(15)


def handler(monitor, password, box=None, display=False):
    auth = 'Basic ' + base64.b64encode(('fm:'+password).encode()).decode()
    html = (ROOT/'painel.html').read_bytes().replace(b'data-api="off"', b'data-api="on"')

    if display:
        html = html.replace(b'data-display="off"', b'data-display="on"')

    class Panel(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(8)
            super().setup()


        def log_message(self, *args):
            pass

        def reply(self, code, body, mime='application/json'):
            self.send_response(code)
            if code == 401:
                self.send_header('WWW-Authenticate','Basic realm="FM Sentinela"')
            self.send_header('Content-Type', mime+'; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            if password and not hmac.compare_digest(self.headers.get('Authorization','').encode(), auth.encode()):
                self.reply(401,b'{}')
                return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            if self.path == '/':
                self.reply(200, html, 'text/html')
            elif box and not display and self.path == '/thermal':
                self.reply(200, json.dumps(box.thermal.history, separators=(',', ':')).encode())
            elif self.path == '/state':
                data = monitor.state()
                if box:
                    data['box'] = box.info(display)
                self.reply(200, json.dumps(data).encode())
            else:
                self.reply(404,b'{}')

        def do_POST(self):
            if not self.allowed():
                return
            if display or self.headers.get('X-FM-Panel') != '1':
                return self.reply(403,b'{}')
            if box and self.path.startswith('/update/'):
                try:
                    box.request(self.path[len('/update/'):])
                except ValueError:
                    return self.reply(400,b'{}')
                except OSError:
                    return self.reply(409,b'{}')
                return self.reply(202,b'{}')
            if self.path != '/limits':
                return self.reply(403,b'{}')
            try:
                n = int(self.headers.get('Content-Length',0))
                if not 0 < n <= 4096:
                    raise ValueError()
                monitor.save(json.loads(self.rfile.read(n)))
            except (ValueError, RecursionError):
                return self.reply(400,b'{}')
            except OSError:
                return self.reply(500,b'{}')
            self.reply(200,b'{}')
    return Panel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--presets', type=Path, default=ROOT/'local.json')
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--telegram', action='store_true')
    parser.add_argument('--bind', default='127.0.0.1', type=ipaddress.IPv4Address)
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--cert', help='Certificado TLS em PEM')
    parser.add_argument('--key', help='Chave privada TLS em PEM')
    parser.add_argument('--ethernet', help='Modo dedicado, interface de rede cabeada')
    args = parser.parse_args()
    if args.ethernet and (not args.cert or len(os.getenv('FM_PASSWORD','')) < 12):
        parser.error('Modo dedicado requer TLS e senha com 12+ caracteres')
    if bool(args.cert) != bool(args.key):
        parser.error('Forneça --cert e --key juntos')
    password = os.getenv('FM_PASSWORD','')
    if args.bind.is_unspecified or (not args.bind.is_loopback and len(password)<12):
        parser.error('Informe o IPv4 da Ethernet e FM_PASSWORD com 12+ caracteres')
    os.umask(0o077)
    config = args.presets
    if not config.exists() and config == ROOT/'local.json':
        config.write_bytes((ROOT/'presets.json').read_bytes())
    rows = validate(json.loads(config.read_text(encoding='utf8')))
    token, owner = os.getenv('FM_TOKEN',''), os.getenv('FM_OWNER','')
    if args.telegram:
        if not args.live or not token or not owner.isdecimal() or int(owner) <= 0:
            parser.error('Telegram exige --live, FM_TOKEN e FM_OWNER')
        queue = Queue(Path.home() / ('.fm-sentinela-'+owner+'.sqlite'))
    monitor = Monitor(rows, queue.put if args.telegram else print, args.live, config)
    box = appliance.Appliance(args.ethernet,args.port) if args.ethernet else None
    endpoint = ('127.0.0.1',8091) if box else (str(args.bind),args.port)
    panel = handler(monitor,'',box,display=True) if box else handler(monitor,password)
    with ThreadingHTTPServer(endpoint, panel) as server:
        if args.cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(args.cert, args.key)
            if box:
                threading.Thread(target=box.thermal.watch, daemon=True).start()
                threading.Thread(target=box.watch, args=(handler(monitor,password,box),ctx), daemon=True).start()
            else:
                server.socket = ctx.wrap_socket(server.socket, server_side=True)
        if args.telegram:
            threading.Thread(target=telegram,args=(monitor,queue,token,int(owner)),daemon=True).start()
        for i in range(2):
            threading.Thread(target=worker,args=(monitor,i),daemon=True).start()
        print('RF' if args.live else 'SIMULAÇÃO', server.server_address, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
