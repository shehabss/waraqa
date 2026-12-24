"""Starts worker processes. No Qt and no PDF library in here."""


def _entry(kind, conn):
    if kind == "render":
        from .render_worker import main
    elif kind == "engine":
        from .engine import main
    elif kind == "jobs":
        from .jobs import main
    else:
        from .winprint import main
    try:
        main(conn)
    except KeyboardInterrupt:
        pass


def spawn(ctx, kind):
    here, there = ctx.Pipe()
    p = ctx.Process(target=_entry, args=(kind, there), daemon=kind in ("render", "engine"), name="sonic-" + kind)
    p.start()
    there.close()
    return p, here
