"""Static server for the test frontend that never lets the browser cache the files.
Run:  python serve.py   (then open http://localhost:4173)"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class NoCache(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("Test frontend: http://localhost:4173")
    ThreadingHTTPServer(("127.0.0.1", 4173), NoCache).serve_forever()
