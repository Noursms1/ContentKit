"""سيرفر وهمي صغير بيحاكي API صور متوافق مع OpenAI، للاختبار بس.

  python mock_images.py PORT PNG_PATH
بيرد على POST /v1/images/generations بـ b64_json لصورة PNG موجودة.
"""
import base64
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    png = b""

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        body = json.dumps({"data": [{"b64_json": base64.b64encode(self.png).decode()}]})
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    port = int(sys.argv[1])
    Handler.png = open(sys.argv[2], "rb").read()
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
