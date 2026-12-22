"""Instalação local e explícita de bancada. Não altera o boot nem os presets."""
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]


def stage(u, version):
    base = u.APP/'releases'
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=base) as folder:
        tmp = Path(folder)/'app'
        tmp.mkdir()
        tmp.chmod(0o755)
        for name in sorted(u.FILES):
            raw = (ROOT/name).read_bytes()
            if name.endswith('.py'):
                compile(raw, name, 'exec')
            digest.update(name.encode()+b'\0'+raw)
            path = tmp/name
            path.write_bytes(raw)
            path.chmod(0o644)
        target = base/('v'+version+'-'+digest.hexdigest()[:16])
        if not target.exists():
            tmp.rename(target)
        elif any((target/n).read_bytes() != (ROOT/n).read_bytes() for n in u.FILES):
            raise ValueError('O diretório de destino diverge do pacote.')
        return target


def install(u, helper=None):
    version = (ROOT/'VERSION').read_text().strip()
    if not re.fullmatch(r'0\.3\.0-alpha\.[1-9][0-9]*', version):
        raise SystemExit('Use esta instalação somente para a bancada 0.3.0-alpha.')
    with (u.APP/'update.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old, channels, ready = u.probe()
        if old == version:
            print('Versão já ativa.', version)
            return
        if old not in ('0.3.0-alpha.1','0.3.0-alpha.2') or (u.APP/'current/VERSION').read_text().strip() != old:
            raise SystemExit('Esta atualização exige a versão ativa 0.3.0-alpha.1 ou alpha.2.')
        if channels != {0, 1} or not ready:
            raise SystemExit('Verifique a Ethernet e os dois SDRs antes de atualizar.')
        target = stage(u, version)
        if helper:
            # O atualizador de sistema precisa reconhecer a nova página HTML.
            src = (ROOT/'scripts/updater.py').read_bytes()
            compile(src, 'updater.py', 'exec')
            temp = helper.with_suffix('.next')
            temp.write_bytes(src)
            temp.chmod(0o644)
            temp.replace(helper)
        print('Reiniciando o serviço de RF e verificando a aquisição…', flush=True)
        message = u.swap(target)
        u.status(message)
        if (u.APP/'current').resolve() != target:
            raise SystemExit(message)
        print('FM Sentinela', version, '· Ethernet e dois canais verificados.')
        with build_opener(ProxyHandler({})).open('http://127.0.0.1:8091/state', timeout=4) as r:
            data = json.load(r)['box'].get('thermal') or {}
        if not data.get('sensors'):
            print('Sem sensores disponíveis. Confira o painel em 10 segundos.')
        for s in data.get('sensors', []):
            x = s['current']
            print(s['id'], 'sem leitura' if x is None else f'{x/1000:.1f} °C')
        if not data.get('saved'):
            print('Persistência térmica ainda não confirmada.')


if __name__ == '__main__':
    if os.geteuid() != 0:
        raise SystemExit('Use a sessão root do BTV.')
    spec = importlib.util.spec_from_file_location('updater',ROOT/'scripts/updater.py')
    updater = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(updater)
    install(updater, Path('/usr/local/lib/monitor-rf/updater.py'))
