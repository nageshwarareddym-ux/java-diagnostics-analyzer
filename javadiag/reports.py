"""CSV reports with spreadsheet-injection protection."""
import csv
import io


def csv_report(data):
    stream=io.StringIO(newline="")
    writer=csv.writer(stream)
    def clean(v):
        s="" if v is None else str(v)
        return "'"+s if s.lstrip().startswith(("=","+","-","@")) or s.startswith(("\t","\n","\r")) else s
    def row(items):writer.writerow([clean(x) for x in items])
    if data["kind"]=="threads":
        row(["thread_id","name","state","category","held_locks","waits_for","waiting_observations","frames"])
        for t in data["threads"]:
            row([t["id"],t["name"],t["state"],t["category"],t["holds"],"; ".join(x["name"] for x in t["waits_for"]),t["waiting_threads"]," | ".join(t["frames"])])
    else:
        row(["class","kind","count","bytes","byte_metric","definitions_or_groups"])
        for t in data["rows"]:row([t["name"],t["kind"],t["count"],t["bytes"],data["metric"],t["definitions"]])
    return stream.getvalue()
