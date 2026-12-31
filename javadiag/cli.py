"""Analyze already-captured diagnostics; never attach to a JVM."""
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .analysis import analyze_stream
from .reports import csv_report


def main(argv=None):
    p=argparse.ArgumentParser(prog="javadiag",description="Local Java thread dump, HPROF and class histogram analyzer")
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="command",required=True)
    for kind in ("threads","hprof","histogram"):
        s=sub.add_parser(kind)
        s.add_argument("input",type=Path)
        s.add_argument("--format",choices=("summary","json","csv"),default="summary")
        s.add_argument("--output",type=Path)
    s=sub.add_parser("serve")
    s.add_argument("--port",type=int,default=8772)
    args=p.parse_args(argv)
    try:
        if args.command=="serve":
            if not 1024<=args.port<=65535:raise ValueError("Port must be from 1024 to 65535.")
            from .server import serve
            serve(args.port);return 0
        if not args.input.is_file():raise ValueError("Input must be a regular file.")
        if args.output and args.output.resolve()==args.input.resolve():raise ValueError("Output must not overwrite the input dump.")
        with args.input.open("rb") as f:
            size=args.input.stat().st_size;data=analyze_stream(args.command,f,size)
        if args.format=="csv":out=csv_report(data)
        elif args.format=="json":out=json.dumps(data,ensure_ascii=False,indent=2)+"\n"
        else:
            info={"kind":data["kind"],"summary":data["summary"],"warnings":data["warnings"]}
            if data["kind"]=="heap":info["metric"]=data["metric"];info["top_classes"]=data["rows"][:10]
            else:info["top_groups"]=data["groups"][:5];info["candidate_cycles"]=data["cycles"]
            out=json.dumps(info,ensure_ascii=False,indent=2)+"\n"
        if args.output:args.output.write_text(out,encoding="utf-8")
        else:sys.stdout.write(out)
        return 0
    except (OSError,ValueError) as exc:
        print(f"javadiag: {exc}",file=sys.stderr);return 2


if __name__=="__main__":raise SystemExit(main())
