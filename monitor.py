"""FM Sentinela • dois canais simultâneos • Ethernet."""
import argparse
import base64
import copy
from collections import deque
import contextlib
import tempfile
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
from urllib.parse import parse_qsl

import radio
import appliance

ROOT = Path(__file__).resolve().parent
LABELS = dict(audio='Áudio baixo', rf='RF baixa', pilot='Piloto baixo', rds='Energia RDS baixa')
RF_KEYS = {'name','mhz','gain','agc','ppm','window'}
RF_DEFAULTS = dict(agc=False, ppm=0, window=1)


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False, encoding='utf8') as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def receiver(row):
    return {k:row[k] for k in RF_KEYS}


def tune(row):
    return (row['mhz'], row['ppm'], row['device'], 0 if row['agc'] else row['gain'])


def overlay(rows, changes):
    if not isinstance(changes, list) or len(changes) != 2 or any(
            not isinstance(r,dict) or set(r) != RF_KEYS for r in changes):
        raise ValueError('Informe os ajustes dos dois receptores.')
    return validate([dict(row, **c) for row,c in zip(rows, changes)])


MINIMUM = dict(audio=-65, rf=-85, pilot=-65, rds=-75)
MAXIMUM = dict(audio=0, rf=0, pilot=-10, rds=-15)


def validate(rows):
    if not isinstance(rows, list) or len(rows) != 2:
        raise ValueError('São necessários dois receptores')
    for p in rows:
        if not isinstance(p, dict):
            raise ValueError('Emissora inválida')
        for k, v in RF_DEFAULTS.items():
            p.setdefault(k, v)
        name, mhz = p.get('name'), p.get('mhz')
        if not isinstance(name,str) or not 1 <= len(name.strip()) <= 40 or not name.isprintable():
            raise ValueError('Nome inválido. Use de 1 a 40 caracteres.')
        p['name'] = name.strip()
        if (type(mhz) not in (float,int) or not 76 <= mhz <= 108
                or round(mhz,2) != mhz):
            raise ValueError('Use de 76 a 108 MHz, com até duas casas decimais.')
        if type(p['agc']) is not bool or type(p['ppm']) is not int or not -100 <= p['ppm'] <= 100:
            raise ValueError('Confira o AGC e a correção em ppm.')
        if type(p['window']) not in (float,int) or p['window'] not in radio.WINDOWS:
            raise ValueError('Janela de RDS inválida.')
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


HDMI_PRIORITY = ('sdr', 'rf', 'audio', 'pilot', 'rds')
GREEN_SECONDS = 120
WHITE_SECONDS = 900


class Incidents:
    """Uma ocorrência por parâmetro. A tela pode reiniciar sem perder a contagem."""
    def __init__(self):
        self.rows = {}

    def begin(self, key, label):
        row = self.rows.get(key)
        if row is None or row['end'] is not None:
            row = dict(key=key, start=time.monotonic(), since=stamp()[-8:], end=None, until=None)
            self.rows[key] = row
        # Uma mudança de gravidade mantém o início da mesma falha.
        row['label'] = label

    def finish(self, key):
        row = self.rows[key]
        row.update(end=time.monotonic(), until=stamp()[-8:])

    def visible(self, now):
        items = []
        for key, row in self.rows.items():
            end = row['end']
            if end is None:
                state, priority, stop = 'active', HDMI_PRIORITY.index(key), now
            else:
                age = now - end
                if age >= GREEN_SECONDS + WHITE_SECONDS:
                    continue
                state = 'recent' if age < GREEN_SECONDS else 'resolved'
                priority, stop = -end, end
            data = dict(key=key, label=row['label'], since=row['since'], until=row['until'],
                        seconds=max(0, int(stop - row['start'])), state=state)
            items.append(((end is not None, priority), data))
        return [item for _, item in sorted(items, key=lambda pair: pair[0])]


class Channel:
    def __init__(self, p, notify, slot=1, history=None):
        self.slot, self.history = slot, history
        self.p = p
        self.notify = notify
        self.generation = 0
        self.rds = deque(maxlen=12)
        self.m = None
        self.at = None
        self.error = None
        self.incidents = Incidents()
        self.active = {}
        self.reset()

    def reset(self):
        self.rds.clear()
        self.below = dict.fromkeys(LABELS, 0)
        self.good = dict.fromkeys(LABELS, 0)
        self.silent = 0

    def event(self, key, kind, text):
        if self.history:
            self.history.append(self.slot, self.p, event=(key, kind, text))
        self.notify(f"{stamp()} · {self.p['name']} {self.p['mhz']} MHz\n{text}")

    def fault(self, text):
        self.reset()
        self.m = None
        self.at = stamp()
        if self.error != text:
            self.incidents.begin('sdr', text)
            self.event('sdr', 'fault', 'Receptor · ' + text)
        self.error = text

    def update(self, m):
        if m['clip'] >= .1:
            if self.history:
                self.history.append(self.slot, self.p, values=[m['clip'] if k=='clip' else None
                                                              for k in appliance.METRICS])
            self.fault('Possível saturação do conversor')
            return
        if self.error:
            self.incidents.finish('sdr')
            self.event('sdr', 'recovery', 'Receptor · leituras retomadas')
        self.error = None
        if 'rds_power' in m:
            m = m.copy()
            power = m.pop('rds_power')
            m['rds_raw'] = m['rds']
            if m['rf'] < self.p['limits']['rf'] or 'rf' in self.active:
                self.rds.clear()
            else:
                self.rds.append(power)
                count = int(self.p['window']/radio.STEP)
                values = list(self.rds)[-count:]
                m['rds'] = radio.db(sum(values)/len(values))
        self.m = m
        self.at = stamp()
        if self.history:
            suspend = m['rf'] < self.p['limits']['rf'] or 'rf' in self.active
            self.history.append(self.slot, self.p, values=[
                None if suspend and k not in ('rf','clip') else m.get(k)
                for k in appliance.METRICS])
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
                self.incidents.begin(k, label)
                self.event(k, 'alert', f'ALERTA · {label} por {seconds} s\n{reading}')
            elif k in self.active and self.good[k] >= 2:
                self.incidents.finish(k)
                self.event(k, 'recovery', f'NORMALIZADO · {self.active.pop(k)}\n{reading}')
            elif k == 'audio' and self.active.get(k) == LABELS[k] and self.silent >= seconds:
                self.active[k] = 'Possível silêncio em L+R'
                self.incidents.begin(k, self.active[k])
                self.event(k, 'alert', f'ALERTA · Possível silêncio em L+R por {seconds} s\n{reading}')

    def state(self):
        return dict(m=self.m, at=self.at, error=self.error, active=self.active, below=self.below)


class Monitor:
    def __init__(self, rows, emit, live=False, config=None, history=None):
        self.history = history
        self.lock = threading.RLock()
        self.log = []
        self.config = config
        self.live = live
        self.emit = emit
        self.bot = None
        self.rows = validate(rows)
        # Separado para a alpha.2 poder voltar a ler os presets originais.
        self.legacy = copy.deepcopy(rows)
        self.rf_path = config.with_suffix('.receivers.json') if config else None
        if self.rf_path and self.rf_path.exists():
            self.rows = overlay(self.rows, json.loads(self.rf_path.read_text(encoding='utf8')))
        self.channels = [Channel(p, self.note, i, history) for i,p in enumerate(self.rows, 1)]

    def receivers(self, changes):
        with self.lock:
            new = overlay(self.rows, changes)
            for p, prev in zip(new, self.rows):
                if p['gain'] not in radio.GAINS and p['gain'] != prev['gain']:
                    raise ValueError('Escolha um ganho válido do receptor.')
            if self.rf_path:
                write_json(self.rf_path, [receiver(r) for r in new])
            changed = []
            for i,(c,p) in enumerate(zip(self.channels,new)):
                if tune(p) != tune(c.p):
                    c.generation += 1
                    changed.append(i+1)
                    c.at = c.m = c.error = None
                    c.active.clear()
                    c.incidents.rows.clear()
                    c.reset()
                elif p['window'] != c.p['window']:
                    c.rds.clear()
                    c.below['rds'] = c.good['rds'] = 0
                c.p = p
            self.rows = new
            return changed

    def note(self, body):
        if not self.live:
            body = 'SIMULAÇÃO · ' + body
        self.log = [body] + self.log[:49]
        try:
            self.emit(body)
        except (OSError, sqlite3.Error) as exc:
            print('Falha ao armazenar aviso', type(exc).__name__, body, flush=True)

    def state(self, display=False, web=False):
        with self.lock:
            channels = [c.state() for c in self.channels]
            if display or web:
                now = time.monotonic()
                for view, channel in zip(channels, self.channels):
                    view['incidents'] = channel.incidents.visible(now)
            return copy.deepcopy(dict(live=self.live, rows=self.rows,
                                      log=[] if display or web else self.log, channels=channels))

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
                legacy = [dict(base,limits=r['limits'],delays=r['delays'])
                          for base,r in zip(self.legacy,candidate)]
                write_json(self.config, legacy)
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
        with monitor.lock:
            preset, generation = c.p, c.generation
        try:
            with contextlib.closing(radio.stream(preset)) as stream:
                for m in stream:
                    with monitor.lock:
                        if generation != c.generation:
                            break
                        c.update(m)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            with monitor.lock:
                if generation != c.generation:
                    continue
                c.fault('Sem leitura do receptor · ' + type(exc).__name__)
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


def tg_api(token, method, **data):
    req = urllib.request.Request('https://api.telegram.org/bot'+token+'/'+method,
                                 json.dumps(data).encode(), {'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            result = json.load(r)
        if result.get('ok'):
            return result['result']
    except Exception:
        pass
    raise ValueError('Telegram indisponível. Confira a conexão, o token, o chat e as permissões.') from None


class Bot:
    """Um único consumidor de getUpdates. A API do painel nunca devolve o segredo."""
    def __init__(self, folder, token='', owner=''):
        self.folder = folder
        self.path = folder/'telegram.json'
        self.lock = threading.Lock()
        self.signal = threading.Event()
        self.message = ''
        self.config = dict(token=token, owner=owner, chat=owner, enabled=bool(token and owner))
        if self.path.exists():
            self.config = json.loads(self.path.read_text(encoding='utf8'))
        self.queue = self.outbox(self.config)

    def outbox(self, cfg):
        if cfg['enabled']:
            return Queue(self.folder / ('.fm-sentinela-'+cfg['chat']+'.sqlite'))

    def public(self):
        c = self.config
        return dict(owner=c['owner'], chat=c['chat'], enabled=c['enabled'],
                    configured=bool(c['token']), message=self.message)

    def configure(self, req):
        if not isinstance(req,dict) or set(req) != {'enabled','owner','chat','token'}:
            raise ValueError('Informe os dados do bot.')
        if type(req['enabled']) is not bool or any(not isinstance(req[k],str) for k in ('token','owner','chat')):
            raise ValueError('Dados do bot inválidos.')
        with self.lock:
            token = req['token'].strip() or self.config['token']
            owner = req['owner'].strip()
            chat = req['chat'].strip() or owner
            if token and not re.fullmatch(r'[0-9]{5,16}:[a-zA-Z0-9_-]{25,100}',token):
                raise ValueError('Formato do token inválido.')
            if ((owner and not re.fullmatch('[1-9][0-9]{0,15}',owner)) or
                    (chat and chat != owner and not re.fullmatch('-[1-9][0-9]{0,15}',chat))):
                raise ValueError('Use o ID privado do proprietário e, opcionalmente, um ID de grupo negativo.')
            if req['enabled']:
                if not owner or not token:
                    raise ValueError('Para ativar, informe o ID do proprietário e o token.')
                tg_api(token,'getMe')
                tg_api(token,'getChat',chat_id=int(chat))
            cfg = dict(enabled=req['enabled'],token=token,owner=owner,chat=chat)
            queue = self.outbox(cfg)
            write_json(self.path,cfg)
            self.queue = queue
            self.message = 'Bot validado.' if queue else 'Envio desativado.'
            self.config = cfg
            self.signal.set()
        return self.public()

    def test(self):
        c = self.config
        if not c['enabled']:
            raise ValueError('Ative e salve o bot antes de testar.')
        tg_api(c['token'],'sendMessage',chat_id=int(c['chat']),
               text=stamp()+' · FM Sentinela · Teste de alertas')
        return self.public()

    def emit(self, body):
        queue = self.queue
        if queue:
            queue.put(body)
        else:
            print(body,flush=True)

    def watch(self, monitor):
        while True:
            self.signal.clear()
            with self.lock:
                c, q = self.config, self.queue
            if not q:
                self.signal.wait()
                continue
            telegram(monitor, q, c['token'], int(c['owner']), int(c['chat']), self, c)


def telegram(monitor, queue, token, owner, chat=None, controller=None, cfg=None):
    def active():
        return controller is None or controller.config is cfg

    def send(text):
        if not active():
            raise InterruptedError()
        tg_api(token,'sendMessage',chat_id=chat or owner,text=text)

    offset = 0
    while active():
        try:
            queue.flush(send)
            updates = tg_api(token,'getUpdates',offset=offset,timeout=4,allowed_updates=['message'])
            for u in updates:
                if not active():
                    return
                offset = u['update_id'] + 1
                msg = u.get('message', {})
                if (msg.get('chat', {}).get('id') == owner and
                        msg.get('from', {}).get('id') == owner and
                        msg.get('chat', {}).get('type') == 'private' and
                        msg.get('text', '').startswith('/')):
                    result = monitor.command(msg['text'].split()[0].split('@')[0])
                    if chat and chat != owner:
                        tg_api(token,'sendMessage',chat_id=owner,text=result)
                    else:
                        queue.put(result)
            if controller and active():
                controller.message = 'Conectado ao Telegram.'
        except Exception as exc:
            if not active():
                return
            print('Telegram indisponível:', type(exc).__name__, flush=True)
            if controller:
                controller.message = 'Falha de comunicação. Nova tentativa em 15 s.'
                controller.signal.wait(15)
            else:
                time.sleep(15)


def handler(monitor, password, box=None, display=False):
    auth = 'Basic ' + base64.b64encode(('fm:'+password).encode()).decode()
    html = (ROOT/'painel.html').read_bytes().replace(b'data-api="off"', b'data-api="on"')

    if display:
        html = html.replace(b'data-display="off"', b'data-display="on"')

    admin = (ROOT/'admin.html').read_bytes() if not display else None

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
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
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
            route, _, query = self.path.partition('?')
            if not display and route in ('/api/series','/api/logs'):
                archive = monitor.history
                if not archive or not archive.readers.acquire(blocking=False):
                    return self.reply(503, b'{}')
                try:
                    params = dict(parse_qsl(query, max_num_fields=8))
                    data = archive.read(route, params, int(time.time()))
                    data['live'] = monitor.live
                    encoded = json.dumps(data, separators=(',',':'), allow_nan=False).encode()
                except (ValueError, OverflowError):
                    return self.reply(400,b'{}')
                except sqlite3.Error:
                    return self.reply(503,b'{}')
                finally:
                    archive.readers.release()
                return self.reply(200, encoded)
            if self.path == '/' or (not display and self.path in ('/analiticos','/logs')):
                self.reply(200, html, 'text/html')
            elif not display and self.path in ('/configuracoes','/atualizacoes'):
                self.reply(200, admin, 'text/html')
            elif not display and self.path == '/settings':
                state = monitor.state()
                data = dict(rows=state['rows'], gains=radio.GAINS, windows=radio.WINDOWS,
                            bot=monitor.bot.public() if monitor.bot else None)
                self.reply(200, json.dumps(data).encode())
            elif not display and box and self.path == '/updates':
                self.reply(200,json.dumps(box.update_info()).encode())
            elif box and not display and self.path == '/thermal':
                self.reply(200, json.dumps(box.thermal.history, separators=(',', ':')).encode())
            elif self.path == '/state':
                data = monitor.state(display=display, web=not display)
                if box:
                    data['box'] = box.info(display)
                data['indicator'] = appliance.panel_indicator(data)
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
            if self.path not in ('/limits','/receivers','/telegram','/telegram/test'):
                return self.reply(403,b'{}')
            try:
                n = int(self.headers.get('Content-Length',0))
                if not 0 < n <= 4096:
                    raise ValueError()
                data = json.loads(self.rfile.read(n))
                result = {}
                if self.path == '/limits':
                    monitor.save(data)
                elif self.path == '/receivers':
                    result['retuned'] = monitor.receivers(data)
                elif not monitor.bot or not password or not box:
                    return self.reply(403,b'{}')
                elif self.path == '/telegram':
                    result = monitor.bot.configure(data)
                else:
                    result = monitor.bot.test()
            except (ValueError, RecursionError) as exc:
                error = str(exc) if type(exc) == ValueError and not self.path.startswith('/telegram') else 'Dados inválidos.'
                if self.path.startswith('/telegram') and type(exc) == ValueError:
                    error = 'Verifique o token, o ID privado, o chat e o acesso ao Telegram.'
                return self.reply(400,json.dumps(dict(error=error)).encode())
            except (OSError,sqlite3.Error):
                return self.reply(500,b'{}')
            self.reply(200,json.dumps(result).encode())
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
    if args.telegram and (not args.live or not token or not owner.isdecimal() or int(owner) <= 0):
        parser.error('Telegram exige --live, FM_TOKEN e FM_OWNER')
    box = appliance.Appliance(args.ethernet,args.port) if args.ethernet else None
    bot = None
    if args.live and (box or args.telegram):
        bot = Bot(Path.home(), token if args.telegram else '', owner if args.telegram else '')
    archive = appliance.History(config.with_suffix('.history.sqlite' if args.live else '.demo.sqlite'),
                                box.thermal if box else None)
    threading.Thread(target=archive.watch, daemon=True).start()
    monitor = Monitor(rows, bot.emit if bot else print, args.live, config, archive)
    monitor.bot = bot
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
        if bot:
            threading.Thread(target=bot.watch,args=(monitor,),daemon=True).start()
        for i in range(2):
            threading.Thread(target=worker,args=(monitor,i),daemon=True).start()
        print('RF' if args.live else 'SIMULAÇÃO', server.server_address, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
