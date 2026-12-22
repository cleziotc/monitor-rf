"""Saída HDMI local e serviço da Ethernet, independentes da aquisição."""
from http.server import ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
import time

VERSION = Path(__file__).with_name('VERSION').read_text().strip()
REQUESTS = Path('/run/monitor-rf')
STATUS = Path('/opt/monitor-rf/update.json')
ACTIONS = ('check', 'install', 'rollback')


def address(iface):
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,15}', iface):
        raise ValueError('Interface inválida')
    try:
        out = subprocess.check_output(['ip', '-j', '-4', 'addr', 'show', 'dev', iface],
                                      timeout=2, stderr=subprocess.DEVNULL)
        for dev in json.loads(out):
            if 'LOWER_UP' not in dev.get('flags', []):
                continue
            for addr in dev.get('addr_info', []):
                if addr.get('scope') == 'global':
                    return str(ipaddress.IPv4Address(addr['local']))
    except (OSError, subprocess.SubprocessError, KeyError, ValueError):
        pass
    return None


def _millidegrees(path):
    try:
        value = int(path.read_text().strip())
        if -50000 <= value <= 200000:
            return value
    except (OSError, ValueError):
        pass
    return None


def _zones(root):
    """Preserva o tipo do driver e associa cada limite à sua própria zona."""
    for zone in sorted(root.glob('thermal_zone[0-9]*')):
        try:
            kind = zone.joinpath('type').read_text().strip()
        except (OSError, ValueError):
            kind = ''
        label = next((name for name in ('CPU', 'DDR', 'GPU', 'SOC')
                      if name.lower() in kind.lower()), kind or zone.name)
        trips = {}
        for path in zone.glob('trip_point_*_type'):
            try:
                trip = path.read_text().strip()
            except (OSError, ValueError):
                continue
            level = _millidegrees(path.with_name(path.name[:-4]+'temp'))
            if trip in ('passive', 'hot', 'critical') and level and level > 0:
                trips[trip] = min(level, trips.get(trip, level))
        yield zone.name + '/' + kind, label, _millidegrees(zone/'temp'), trips


class Temperatures:
    """Uma coleta por equipamento, sem usar o lock dos canais nem depender da LAN."""
    def __init__(self, path, root=Path('/sys/class/thermal')):
        self.path, self.root = path, root
        self.buckets = {}
        self.pending = set()
        self.minute = None
        self.loaded = False
        self.summary = None
        self.history = {}
        self.updated = 0

    def persist(self, minute):
        # Relógio pode saltar após o primeiro NTP. Só publica a janela em uso.
        with sqlite3.connect(self.path, timeout=1) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS thermal(
                minute INTEGER, sensor TEXT, low INTEGER, high INTEGER, peak INTEGER,
                PRIMARY KEY(minute, sensor))''')
            if not self.loaded:
                for m, key, low, high, peak in db.execute(
                        'SELECT * FROM thermal WHERE minute BETWEEN ? AND ?', (minute-1439, minute)):
                    self.merge((m, key), low, high, peak)
            db.execute('DELETE FROM thermal WHERE minute <= ?', (minute-1440,))
            db.executemany('INSERT OR REPLACE INTO thermal VALUES(?,?,?,?,?)',
                           [(*k, *self.buckets[k]) for k in self.pending])
        self.loaded = True
        self.pending.clear()

    def merge(self, key, low, high, peak):
        old = self.buckets.get(key)
        if old:
            low = min(old[0], low)
            if old[1] >= high:
                high, peak = old[1:]
        self.buckets[key] = low, high, peak

    def sample(self, now):
        minute = now // 60
        changed = minute != self.minute
        zones = {key: (label, value, trips) for key, label, value, trips in _zones(self.root)}
        if changed:
            if self.minute is not None and abs(minute-self.minute) > 1:
                self.loaded = False
            self.buckets = {k:v for k,v in self.buckets.items() if minute-1440 < k[0] <= minute}
            self.pending.intersection_update(self.buckets)
        for key, (_, value, _) in zones.items():
            if value is not None:
                self.merge((minute, key), value, value, now)
                self.pending.add((minute, key))
        if changed or not self.loaded:
            try:
                self.persist(minute)
            except sqlite3.Error as exc:
                if changed:
                    print('Histórico térmico em memória:', type(exc).__name__, flush=True)
                self.loaded = False
        self.minute = minute
        sensors = []
        history = {}
        for key, (label, value, trips) in zones.items():
            rows = [[m*60, *v] for (m,k),v in self.buckets.items() if k == key]
            rows.sort()
            best = max(rows, key=lambda row: row[2], default=[None]*4)
            sensors.append(dict(id=key, label=label, current=value, trips=trips,
                                peak=best[2], at=best[3]))
            history[key] = rows
        # As referências publicadas são imutáveis até a próxima coleta.
        self.history = history
        self.summary = dict(ts=now, sensors=sensors, saved=self.loaded)
        self.updated = time.monotonic()

    def info(self):
        if time.monotonic()-self.updated > 30:
            return None
        return self.summary

    def watch(self):
        while True:
            try:
                self.sample(int(time.time()))
            except Exception as exc:
                self.summary = None
                print('Leitura térmica indisponível:', type(exc).__name__, flush=True)
            time.sleep(10)


class Appliance:
    def __init__(self, iface, port):
        self.iface, self.port = iface, port
        self.ip = None
        self.thermal = Temperatures(Path.home() / "thermal.sqlite")
        self.ready = False

    def info(self, display):
        state = dict(version=VERSION, ip=self.ip, port=self.port, ready=self.ready,
                     interface=self.iface, display=display, thermal=self.thermal.info())
        return state

    def update_info(self):
        try:
            data = json.loads(STATUS.read_text())
        except (OSError, ValueError):
            data = {'message':'Nenhuma consulta realizada.'}
        try:
            previous = (STATUS.parent/'previous/VERSION').read_text().strip()
        except OSError:
            previous = None
        pending = any((REQUESTS/k).exists() for k in ACTIONS)
        return dict(data, version=VERSION, previous=previous, busy=pending or data.get('busy',False))

    def request(self, action):
        if action not in ACTIONS:
            raise ValueError('Ação inválida')
        if any((REQUESTS/k).exists() for k in ACTIONS):
            raise FileExistsError()
        (REQUESTS/action).touch(mode=0o600, exist_ok=False)

    def watch(self, panel, context):
        server = None
        while True:
            ip = address(self.iface)
            if ip != self.ip or (ip and not self.ready):
                self.ready = False
                if server:
                    server.shutdown()
                    server.server_close()
                    server = None
                self.ip = ip
                if ip:
                    try:
                        server = ThreadingHTTPServer((ip, self.port), panel)
                        server.socket = context.wrap_socket(server.socket, server_side=True,
                                                            do_handshake_on_connect=False)
                        threading.Thread(target=server.serve_forever, daemon=True).start()
                        self.ready = True
                    except OSError as exc:
                        print('Painel Ethernet indisponível', type(exc).__name__, flush=True)
            time.sleep(3)
