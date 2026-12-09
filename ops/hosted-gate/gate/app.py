"""Webhook receiver: verify, route, dedupe, queue; a worker sets vacua/hosted-gate statuses."""
import json
import logging
import os
import queue
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from gate import events, reconcile, runner, statuses
from gate.signature import verify_signature

CONTEXT = "vacua/hosted-gate"
# Bumped when a gate fix must reach heads that already have a final status: the reconcile sweep
# re-runs any success/failure written by an older build (its description lacks this tag).
STATUS_TAG = "[gate-v2] "
MAX_BODY = 1024 * 1024
log = logging.getLogger("gate")


class Gate:
    def __init__(self, secret, token, repo, branches, commands, timeout=600, depth=16):
        self.secret, self.token, self.repo = secret, token, repo
        self.branches, self.commands, self.timeout = set(branches), commands, timeout
        self.jobs = queue.Queue(maxsize=depth)
        self.seen, self.lock = OrderedDict(), threading.Lock()

    def first_delivery(self, delivery_id):
        with self.lock:
            if delivery_id in self.seen:
                return False
            self.seen[delivery_id] = True
            while len(self.seen) > 1000:
                self.seen.popitem(last=False)
            return True

    def forget(self, delivery_id):
        with self.lock:
            self.seen.pop(delivery_id, None)

    def process(self, sha):
        def put(state, text):
            statuses.set_status(self.token, self.repo, sha, state, STATUS_TAG + text, CONTEXT)
        try:
            put("pending", "running hosted gate")
            ok, text = runner.run_gate(self.token, self.repo, sha, self.commands, self.timeout)
            put("success" if ok else "failure", text)
        except Exception:
            log.exception("gate error for %s", sha)
            try:
                put("error", "gate infrastructure error")
            except Exception:
                log.exception("could not report error for %s", sha)

    def worker(self):
        while True:
            self.process(self.jobs.get())


def make_handler(gate):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, text=""):
            data = text.encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, "ok") if self.path == "/healthz" else self.reply(404)

        def do_POST(self):
            if self.path != "/webhook":
                return self.reply(404)
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self.reply(411)
            if not 0 <= length <= MAX_BODY:
                return self.reply(413)
            body = self.rfile.read(length)
            if not verify_signature(gate.secret, body, self.headers.get("X-Hub-Signature-256")):
                return self.reply(401)
            event, delivery = self.headers.get("X-GitHub-Event", ""), self.headers.get("X-GitHub-Delivery", "")
            if event == "ping":
                return self.reply(200, "pong")
            try:
                payload = json.loads(body)
            except ValueError:
                return self.reply(400)
            sha = events.target_for(event, payload, gate.repo, gate.branches)
            if not sha:
                return self.reply(202, "ignored")
            if not delivery or not gate.first_delivery(delivery):
                return self.reply(200, "duplicate")
            try:
                gate.jobs.put_nowait(sha)
            except queue.Full:
                gate.forget(delivery)
                return self.reply(503, "busy")
            self.reply(202, "queued")
    return Handler


def main():
    gate = Gate(os.environ["GATE_WEBHOOK_SECRET"].encode(), os.environ["GATE_GITHUB_TOKEN"],
                os.environ["GATE_REPO"], os.environ.get("GATE_BRANCHES", "main").split(","),
                json.loads(os.environ["GATE_COMMANDS"]), int(os.environ.get("GATE_TIMEOUT", "600")))
    threading.Thread(target=gate.worker, daemon=True).start()
    interval = int(os.environ.get("GATE_SWEEP_INTERVAL", "600"))  # 0 disables the sweep
    if interval > 0:
        threading.Thread(target=reconcile.loop, daemon=True, args=(
            gate, reconcile.github_get(gate.token), CONTEXT, interval,
            int(os.environ.get("GATE_STALE_AFTER", "1800"))), kwargs={
            "retry_after": int(os.environ.get("GATE_RETRY_AFTER", "300")),
            "max_retries": int(os.environ.get("GATE_ERROR_RETRIES", "2")),
            "tag": STATUS_TAG}).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), make_handler(gate)).serve_forever()


if __name__ == "__main__":
    main()
