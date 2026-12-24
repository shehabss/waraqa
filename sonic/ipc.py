"""UI side of the worker processes. Nothing here ever blocks the window."""
import queue
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from . import procs


class Worker(QObject):
    got = Signal(object, object)
    died = Signal()

    def __init__(self, ctx, kind, ready=None, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.closing = False
        self.proc, self.conn = ready or procs.spawn(ctx, kind)
        self.out = queue.SimpleQueue()
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._write, daemon=True).start()

    def _read(self):
        try:
            while True:
                head = self.conn.recv()
                blob = self.conn.recv_bytes() if head.get("bin") else None
                self.got.emit(head, blob)
        except (EOFError, OSError, RuntimeError, TypeError):
            pass
        try:
            if not self.closing:
                self.died.emit()
        except RuntimeError:
            pass

    def _write(self):
        while True:
            m = self.out.get()
            if m is None:
                try:
                    self.conn.close()
                except OSError:
                    pass
                return
            try:
                self.conn.send(m)
            except (OSError, ValueError):
                return

    def send(self, m):
        self.out.put(m)

    def stop(self):
        self.closing = True
        self.out.put(None)


class Engine(QObject):
    """call(op, doc, args, cb) -> cb(result, blob, error)"""
    crashed = Signal()

    def __init__(self, ctx, ready=None):
        super().__init__()
        self.ctx = ctx
        self.n = 0
        self._start(ready)

    def _start(self, ready=None):
        self.cbs = {}
        self.w = Worker(self.ctx, "engine", ready, self)
        self.w.got.connect(self._got, Qt.QueuedConnection)
        self.w.died.connect(self._died, Qt.QueuedConnection)

    def _died(self):
        old = self.cbs
        self._start()
        for cb in old.values():
            if cb:
                cb(None, None, "crashed")
        self.crashed.emit()

    def call(self, op, doc=None, args=None, cb=None):
        self.n += 1
        self.cbs[self.n] = cb
        self.w.send({"id": self.n, "op": op, "doc": doc, "args": args or {}})

    def _got(self, head, blob):
        cb = self.cbs.pop(head["id"], None)
        if head.get("trace"):
            print(head["trace"])
        if cb:
            cb(head.get("res"), blob, head.get("err"))


class RenderPool(QObject):
    """Free helpers pull the most useful work from the providers, so nothing stale is ever queued."""

    def __init__(self, ctx, ready=()):
        super().__init__()
        self.ctx = ctx
        self.workers = []
        self.providers = []
        self.t = QTimer(self, singleShot=True, interval=0)
        self.t.timeout.connect(self._pump)
        for r in ready:
            self.add(r)

    def add(self, ready=None):
        w = Worker(self.ctx, "render", ready, self)
        w.cb = None
        w.busy = False
        w.got.connect(lambda h, b, w=w: self._got(w, h, b), Qt.QueuedConnection)
        w.died.connect(lambda w=w: self._died(w), Qt.QueuedConnection)
        self.workers.append(w)
        self.pump()

    def _died(self, w):
        if w in self.workers:
            self.workers.remove(w)
        cb, w.cb = w.cb, None
        if cb:
            cb({"err": "crashed"}, None)
        self.add()

    def pump(self):
        if not self.t.isActive():
            self.t.start()

    def _pump(self):
        for w in self.workers:
            if w.busy:
                continue
            for p in self.providers:
                job = p(w)
                if job:
                    msg, w.cb = job
                    w.busy = True
                    w.send(msg)
                    break
            else:
                return

    def forget(self, prefix):
        for w in self.workers:
            w.send({"k": "forget", "prefix": prefix})

    def _got(self, w, head, blob):
        if head["k"] == "forget":
            return
        cb, w.cb = w.cb, None
        w.busy = False
        if cb:
            cb(head, blob)
        self.pump()


class Jobs(QObject):
    def __init__(self, ctx, kind="jobs"):
        super().__init__()
        self.ctx, self.kind = ctx, kind
        self.idle = []
        self.active = {}
        self.n = 0

    def _new(self):
        w = Worker(self.ctx, self.kind, None, self)
        w.jobs = {}
        w.got.connect(lambda h, b, w=w: self._got(w, h), Qt.QueuedConnection)
        w.died.connect(lambda w=w: self._died(w), Qt.QueuedConnection)
        return w

    def run(self, job, args, cb, progress=None, worker=None):
        self.n += 1
        w = worker or (self.idle.pop() if self.idle else self._new())
        w.jobs[self.n] = (cb, progress, worker is None)
        w.send({"id": self.n, "job": job, "args": args})
        return w

    def _died(self, w):
        jobs, w.jobs = w.jobs, {}
        if w in self.idle:
            self.idle.remove(w)
        for cb, _, _ in jobs.values():
            cb(None, "crashed")

    def _got(self, w, h):
        cb, prog, pooled = w.jobs.get(h["id"], (None, None, False))
        if "progress" in h:
            if prog:
                prog(*h["progress"])
            return
        w.jobs.pop(h["id"], None)
        if h.get("trace"):
            print(h["trace"])
        if pooled:
            if len(self.idle) < 1:
                self.idle.append(w)
            else:
                w.stop()
        if cb:
            cb(h.get("res"), h.get("err"))
