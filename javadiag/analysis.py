"""Entry points shared by the CLI and loopback dashboard."""
from . import heap,threads


def analyze_stream(kind,stream,size):
    if kind=="hprof":return heap.analyze(stream,size)
    if kind not in ("threads","histogram"):raise ValueError("Unknown analysis type.")
    if not 0<size<=threads.MAX_TEXT:raise ValueError("Text file must be between 1 byte and 32 MiB.")
    raw=stream.read(size)
    if len(raw)!=size:raise ValueError("Truncated text input.")
    try:
        if raw.startswith((b"\xff\xfe",b"\xfe\xff")):
            text=raw.decode("utf-16")
        else:text=raw.decode("utf-8-sig")
    except UnicodeError:raise ValueError("Text dump must be valid UTF-8 or BOM-marked UTF-16.") from None
    return threads.analyze(text) if kind=="threads" else heap.histogram(text)
