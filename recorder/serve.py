# The touch recorder's server on the Mac: serves touch-recorder.html to the phone over Wi-Fi and receives each take's
# log, so nothing has to be shared or AirDropped from the phone (Telegram's in-app browser, for one, cannot).
# Logs land in recorder/logs/. Only this folder is served; nothing else on the Mac is reachable.
#   python3 serve.py [port]        then open http://<the Mac's Wi-Fi address>:<port>/ on the phone
import http.server, json, os, socket, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "logs")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8860
MAX = 20 * 1024 * 1024  # a 60 s take with many fingers is well under this

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def do_GET(self):
        if self.path in ("/", ""):
            self.path = "/touch-recorder.html"
        if self.path.startswith("/logs"):  # the logs are for the Mac, not for whoever is on the Wi-Fi
            return self.send_error(404)
        return super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # a fixed page reaches the phone at the next refresh
        super().end_headers()

    def do_POST(self):
        if self.path != "/log":
            return self.send_error(404)
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAX:
            return self.send_error(413)
        try:
            log = json.loads(self.rfile.read(n))
            assert log.get("meta", {}).get("kind") == "vetto-touch-log" and isinstance(log.get("events"), list)
        except Exception:
            return self.send_error(400, "not a touch log")
        os.makedirs(LOGS, exist_ok=True)
        name = "touch-log-" + time.strftime("%Y-%m-%d-%H%M%S") + ".json"
        with open(os.path.join(LOGS, name), "w") as f:
            json.dump(log, f)
        print(f"saved logs/{name}: {len(log['events'])} points, {log['meta'].get('duration_ms', 0) / 1000:.1f} s", flush=True)
        body = json.dumps({"saved": name}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def wifi_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()

if __name__ == "__main__":
    print(f"On the phone (same Wi-Fi), open:  http://{wifi_address()}:{PORT}/", flush=True)
    print(f"Logs arrive in {LOGS}", flush=True)
    http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
