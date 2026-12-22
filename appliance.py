"""Saída HDMI local e serviço da Ethernet, independentes da aquisição."""
from http.server import ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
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


class Appliance:
    def __init__(self, iface, port):
        self.iface, self.port = iface, port
        self.ip = None
        self.ready = False

    def info(self, display):
        state = dict(version=VERSION, ip=self.ip, port=self.port, ready=self.ready,
                     interface=self.iface, display=display)
        if not display:
            try:
                state['updates'] = json.loads(STATUS.read_text())
            except (OSError, ValueError):
                state['updates'] = {'message':'Nenhuma consulta realizada.'}
        return state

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
