"""HTTP interface and local launcher. Catalog rules live in catalog.py."""
import argparse
import csv
import json
import sqlite3
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from catalog import Library, ROOT

FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/desk.js": ("desk.js", "text/javascript; charset=utf-8"),
    "/desk.css": ("desk.css", "text/css; charset=utf-8"),
    "/guide": ("Guide.html", "text/html; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, data, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        try:
            if url.path in FILES:
                filename, mime = FILES[url.path]
                self.respond(200, (ROOT / filename).read_bytes(), mime)
            elif url.path == "/api/catalog":
                args = {k:v[0] for k,v in parse_qs(url.query).items() if k in {"query","category","status","page"}}
                self.respond(200, self.server.library.page(**args))
            elif url.path == "/api/library":
                self.respond(200, self.server.library.display_books())
            elif url.path == "/api/identity":
                self.respond(200, {"app":"library-desk-v2","db":str(self.server.library.path)})
            else:
                self.respond(404, {"error":"Page not found."})
        except ValueError as exc:
            self.respond(400, {"error":str(exc)})
        except (OSError, sqlite3.Error):
            self.respond(503, {"error":"The desk could not read its files."})

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, {"error":"JSON required."})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4_194_304:
                raise ValueError("Upload a smaller file (maximum request size 4 MiB).")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Invalid request.")
            lib = self.server.library
            if self.path == "/api/add":
                result = {"id":lib.add_book(data.get("title"), data.get("author"), data.get("category"), data.get("shelf",""))}
            elif self.path == "/api/issue":
                lib.issue_book(data.get("id"), data.get("borrower",""), data.get("due",""))
                result = {"id":data["id"]}
            elif self.path == "/api/return":
                lib.return_book(data.get("id"))
                result = {"id":data["id"]}
            elif self.path == "/api/name":
                lib.rename(data.get("name"))
                result = {"ok":True}
            elif self.path == "/api/import":
                result = {"count":lib.import_csv(data.get("csv"))}
            else:
                return self.respond(404, {"error":"Unknown action."})
            self.respond(200, result)
        except (ValueError, csv.Error) as exc:
            self.respond(400, {"error":str(exc)})
        except sqlite3.Error:
            self.respond(503, {"error":"The catalog is busy or could not be saved. Try again."})


def main():
    parser = argparse.ArgumentParser(description="Start the local circulation desk.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=ROOT/"library.sqlite3")
    parser.add_argument("--empty", action="store_true", help="Skip starter records when initializing this database.")
    parser.add_argument("--open", action="store_true", help="Open the desk in your browser.")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        try:
            with urlopen(url + "/api/identity", timeout=2) as response:
                identity = json.load(response)
            if identity != {"app":"library-desk-v2","db":str(args.db.resolve())}:
                raise ValueError("Different desk")
        except Exception:
            raise SystemExit(f"Cannot open port {args.port}. Close the older desk or choose --port 8770. {exc}") from None
        if args.open:
            webbrowser.open(url)
        return
    with server:
        server.library = Library(args.db, empty=args.empty)
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
