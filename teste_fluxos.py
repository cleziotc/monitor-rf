"""Bancada de dois fluxos sintéticos em tempo real. Executar como script no Linux."""
import tempfile,json,time,os
from pathlib import Path
import radio, monitor
import threading
with tempfile.TemporaryDirectory() as folder:
    d=Path(folder)
    for i, mode in enumerate(['silence','normal']):
        (d/str(i)).write_bytes(radio.synthetic(mode))
    fake=d/'rtl_sdr'
    fake.write_text("""#!/usr/bin/env python3
import sys,os,time,pathlib
f=pathlib.Path(__file__).parent/sys.argv[2]
b=f.read_bytes()
try:
    for i in range(60):
        sys.stdout.buffer.write(b)
        sys.stdout.buffer.flush()
        time.sleep(.25)
except BrokenPipeError:
    pass
""")
    fake.chmod(0o700)
    os.environ['PATH']=str(d)+':'+os.environ['PATH']
    sent=[]
    m=monitor.Monitor(json.loads(Path('presets.json').read_text()),sent.append)
    def run(c):
        g=radio.stream(c.p)
        try:
            for i in range(41):
                v=next(g)
                with m.lock:
                    c.update(v)
        finally:
            g.close()
    threads=[threading.Thread(target=run,args=(c,)) for c in m.channels]
    for t in threads:t.start()
    for t in threads:t.join()
    print(sent, m.command('/status'))
    assert len(sent)==1 and 'silêncio' in sent[0] and 'Classic Pan' in sent[0]
    assert m.channels[1].m['rf']>-20
