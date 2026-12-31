"""Optional real OpenJDK validation with synthetic Java processes (Linux / JDK 17+)."""
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from javadiag.heap import analyze as heap
from javadiag.threads import analyze as threads


def await_text(path,needle,seconds=20):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        text=path.read_text(encoding="utf-8",errors="replace")
        if needle in text:return text
        time.sleep(.1)
    raise RuntimeError("Expected synthetic JVM fixture output not received.")


def main():
    if not shutil.which("java"):raise RuntimeError("OpenJDK with source launcher is required.")
    fixtures=Path(__file__).with_name("fixtures")
    with tempfile.TemporaryDirectory(prefix="diag-test-",dir=Path.cwd()) as directory:
        root=Path(directory);dump=root/"fixture.hprof"
        subprocess.run(["java","-XX:-UsePerfData","-Xms16m","-Xmx32m",str(fixtures/"HeapFixture.java"),str(dump)],check=True,timeout=40)
        with dump.open("rb") as f:result=heap(f,dump.stat().st_size)
        assert result["summary"]["objects"]>0 and result["summary"]["unresolved_objects"]==0
        assert any(row["name"]=="byte[]" and row["bytes"]>=16*4096 for row in result["rows"])
        print("Real JVM HPROF passed:",result["summary"]["objects"],"objects,",result["summary"]["class_groups"],"groups")
        if os.name!="posix":raise RuntimeError("The real thread dump fixture requires POSIX SIGQUIT.")
        log=root/"thread.txt"
        with log.open("wb") as output:
            proc=subprocess.Popen(["java","-XX:-UsePerfData","-Xms16m","-Xmx32m",str(fixtures/"ThreadFixture.java")],
                                  stdout=output,stderr=subprocess.STDOUT)
            try:
                await_text(log,"FIXTURE_READY")
                os.kill(proc.pid,signal.SIGQUIT)
                captured=await_text(log,"Found 1 deadlock.")
                result=threads(captured)
                assert result["summary"]["reported_deadlocks"]==1
                assert result["summary"]["candidate_cycles"]>=1
                assert {"synthetic-deadlock-A","synthetic-deadlock-B"} in [{x["name"] for x in part} for part in result["cycles"]]
                print("Real JVM thread dump passed:",result["summary"]["threads"],"threads, reported and inferred deadlock")
            finally:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()


if __name__=="__main__":main()
