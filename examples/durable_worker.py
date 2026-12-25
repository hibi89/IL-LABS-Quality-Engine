"""Child for durable.py. No user path, query, or executable input."""
import os
from pathlib import Path
import sqlite3
import sys
from time import process_time_ns


def report(code):
    # Direct pipe write survives os._exit; neither Python nor SQLite closes cleanly.
    if sys.platform == 'win32':
        import ctypes
        class Counters(ctypes.Structure):
            _fields_ = [('cb',ctypes.c_uint32),('faults',ctypes.c_uint32)] + [
                ('v'+str(i),ctypes.c_size_t) for i in range(8)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(-1),ctypes.byref(counters),counters.cb):
            raise OSError('child memory counter unavailable')
        peak = counters.v0
    else:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform!='darwin':
            peak *= 1024
    print(code,process_time_ns(),peak,flush=True)


def stop(code):
    report(code)
    os._exit(code)


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ('debit','split','commit'):
        raise SystemExit('For use by the disposable recovery fixture only')
    nonce = sys.stdin.buffer.read(65)
    if len(nonce)!=64 or Path('fixture-only').read_bytes()!=nonce:
        raise SystemExit('Missing isolated fixture')
    c = sqlite3.connect(Path('inventory.db').resolve().as_uri()+'?mode=rw', uri=True)
    c.execute('PRAGMA synchronous=FULL')
    c.execute('BEGIN IMMEDIATE')
    c.execute('UPDATE stores SET amount=amount-3 WHERE id=1')
    if sys.argv[1]=='split':
        c.commit()  # Deliberate partial persistence, confined to this test directory.
    if sys.argv[1]!='commit':
        stop(41)
    c.execute('UPDATE stores SET amount=amount+3 WHERE id=2')
    c.execute("INSERT INTO done VALUES ('A')")
    c.commit()
    stop(42)


if __name__=='__main__':
    main()
