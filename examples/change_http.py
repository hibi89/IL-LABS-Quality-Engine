"""Optional localhost-only in-memory sandbox. No files, credentials or production requests."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer

from quality_engine.change_adapter import operations
from quality_engine.change_demo import STAGES, shop, target
from quality_engine.change_spec import validate
from quality_engine.contracts import canonical, decode_json, digest, keys, require


def server(build, port=0):
    spec, _ = shop()
    t = target(build)
    context = dict(protocol="qe-sandbox/1", build=t.build, version=t.version,
                   spec_id=digest(spec), sandbox=True)
    valid = {canonical(op) for case in validate(spec).values()
             for op in operations(spec, case, "loopback")}

    class Sandbox(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.connection.settimeout(3)
            try:
                require(self.path == "/qe/v3/test", "wrong path")
                require(self.headers.get("Content-Type") == "application/json" and
                        not self.headers.get("Origin"), "unexpected request")
                size = int(self.headers.get("Content-Length", "0"))
                require(0 < size <= 8192, "bad size")
                data = decode_json(self.rfile.read(size))
                keys(data, ("scope", "request"))
                require(canonical(data["scope"]) == canonical(context)
                        and canonical(data["request"]) in valid, "out of scope")
                answer = t.call(data["request"], 1000)
                raw = canonical(dict(scope=context, request_id=digest(data), result=answer))
            except (ValueError, KeyError, TypeError, OSError, RecursionError):
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    return HTTPServer(("127.0.0.1", port), Sandbox)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("build", choices=sorted({name for pair in STAGES.values() for name in pair}))
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    with server(args.build, args.port) as sandbox:
        print(f"Synthetic test adapter only. --endpoint {sandbox.server_port} {args.build} shop-1",
              flush=True)
        try:
            sandbox.serve_forever()
        except KeyboardInterrupt:
            pass
