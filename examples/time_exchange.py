"""Benchmark wrapper around the real exchange CLI. Process cost to stderr only."""
import sys
from time import process_time
from quality_engine.__main__ import main
from quality_engine.contracts import canonical


def peak_bytes():
    if sys.platform!='win32':
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)
    import ctypes
    class Counters(ctypes.Structure):
        _fields_ = [('size',ctypes.c_uint32),('faults',ctypes.c_uint32)]+[
            ('v'+str(i),ctypes.c_size_t) for i in range(8)]
    data = Counters()
    data.size = ctypes.sizeof(data)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(data),data.size):
        raise OSError('memory counter unavailable')
    return data.v0


if __name__=='__main__':
    code = main(['exchange',*sys.argv[1:]])
    sys.stderr.buffer.write(canonical(dict(cpu=process_time(),peak=peak_bytes()))+b'\n')
    raise SystemExit(code)
