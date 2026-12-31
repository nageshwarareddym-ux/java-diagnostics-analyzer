import http.client
import io
import json
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from javadiag.analysis import analyze_stream
from javadiag.demo import THREADS,HISTOGRAM
from javadiag.threads import analyze as threads
from javadiag.heap import analyze as heap,histogram
from javadiag.reports import csv_report
from javadiag.server import LocalServer


def hprof(ids=4,segmented=True,unknown=False,end=True):
    b=lambda n:n.to_bytes(1,"big")
    h=lambda n:n.to_bytes(2,"big")
    i=lambda n:n.to_bytes(4,"big")
    ident=lambda n:n.to_bytes(ids,"big")
    rec=lambda tag,v:b(tag)+i(0)+i(len(v))+v
    prefix=b"JAVA PROFILE 1.0.2\0"+i(ids)+bytes(8)
    prefix+=rec(1,ident(1)+b"example/Foo")
    prefix+=rec(1,ident(2)+b"[Ljava/lang/Object;")
    prefix+=rec(2,i(1)+ident(11)+i(0)+ident(1))
    prefix+=rec(2,i(2)+ident(12)+i(0)+ident(2))
    # Class metadata with one constant, static and instance field; one root.
    segment=b(0x20)+ident(11)+i(0)+bytes(ids*6)+i(12)+h(1)+h(0)+b(10)+i(7)+h(1)+ident(3)+b(2)+ident(0)+h(1)+ident(4)+b(10)
    segment+=b(0xff)+ident(99)
    segment+=b(0x21)+ident(99)+i(0)+ident(11)+i(4)+bytes(4)
    segment+=b(0x21)+ident(100)+i(0)+ident(11)+i(4)+bytes(4)
    segment+=b(0x22)+ident(101)+i(0)+i(3)+ident(12)+bytes(ids*3)
    segment+=b(0x23)+ident(102)+i(0)+i(6)+b(8)+bytes(6)
    if unknown:segment+=b(0xed)
    if segmented:
        return prefix+rec(0x1c,segment)+(rec(0x2c,b"") if end else b"")
    return prefix+rec(0x0c,segment)


class ThreadsTests(unittest.TestCase):
    def test_demo(self):
        r=threads(THREADS);s=r["summary"]
        self.assertEqual(s["threads"],6);self.assertEqual(s["states"]["BLOCKED"],2)
        self.assertEqual(s["reported_deadlocks"],1);self.assertEqual(s["candidate_cycles"],1)
        self.assertEqual({x["name"] for x in r["cycles"][0]},{"payment-worker-1","payment-worker-2"})
        self.assertGreaterEqual(s["stack_groups"],2)
    def test_monitor_wait_releases_lock(self):
        raw='''"A" #1 tid=0x1 nid=0x1
 java.lang.Thread.State: WAITING
 at java.lang.Object.wait(Native Method)
 - waiting on <0x99>
 - locked <0x99>
"B" #2 tid=0x2 nid=0x2
 java.lang.Thread.State: BLOCKED
 - waiting to lock <0x99>
'''
        r=threads(raw);self.assertEqual(r["summary"]["contended_locks"],0);self.assertEqual(r["threads"][0]["holds"],0)
    def test_ownable_synchronizers(self):
        raw='''"A" #1 tid=0x1 nid=0x1
 java.lang.Thread.State: WAITING
 - parking to wait for <0x10>
 Locked ownable synchronizers:
 - <0x20> (a java.util.concurrent.locks.ReentrantLock$NonfairSync)
"B" #2 tid=0x2 nid=0x2
 java.lang.Thread.State: WAITING
 - parking to wait for <0x20>
 Locked ownable synchronizers:
 - <0x10> (a java.util.concurrent.locks.ReentrantLock$NonfairSync)
'''
        self.assertEqual(threads(raw)["summary"]["candidate_cycles"],1)
    def test_multiple_snapshots_rejected(self):
        for raw in (THREADS+"\n"+THREADS,'"A" tid=0x1 nid=0x1\n"A" tid=0x1 nid=0x1'):
            with self.assertRaises(ValueError):threads(raw)
    def test_ambiguous_lock_owner(self):
        raw='''"A" tid=0x1 nid=0x1
 - locked <0xaa>
"B" tid=0x2 nid=0x2
 - locked <0xaa>
"C" tid=0x3 nid=0x3
 - waiting to lock <0xaa>
'''
        r=threads(raw);self.assertEqual(r["summary"]["contended_locks"],0);self.assertIn("ambiguous",r["warnings"][-2])
    def test_invalid_text(self):
        for s in ("not a dump",'{"threads":[]}',""):
            with self.assertRaises(ValueError):threads(s)
    def test_csv_escapes_formula(self):
        data=threads('"=SUM(1,2)" #1 tid=0x1 nid=0x1\n java.lang.Thread.State: RUNNABLE')
        self.assertIn("'=SUM",csv_report(data))
    def test_unknown_state_and_no_deadlock_report(self):
        r=threads('"VM Thread" os_prio=0 tid=0x2 nid=0x3 runnable')
        self.assertEqual(r["summary"]["states"],{"UNKNOWN":1});self.assertIsNone(r["summary"]["reported_deadlocks"])


class HeapTests(unittest.TestCase):
    def test_hprof_4_and_8_byte_ids(self):
        for ids in (4,8):
            with self.subTest(ids=ids):
                raw=hprof(ids);r=heap(io.BytesIO(raw),len(raw))
                self.assertEqual(r["summary"]["objects"],4)
                self.assertEqual(r["summary"]["bytes"],8+ids*3+6)
                self.assertEqual(r["summary"]["roots"],1)
                self.assertEqual(r["summary"]["class_definitions"],1)
                self.assertEqual(r["summary"]["unresolved_objects"],0)
                byname={row["name"]:row for row in r["rows"]}
                self.assertEqual(byname["example.Foo"]["count"],2)
                self.assertEqual(byname["java.lang.Object[]"]["bytes"],ids*3)
                self.assertEqual(byname["byte[]"]["bytes"],6)
    def test_single_heap(self):
        raw=hprof(4,segmented=False)
        self.assertEqual(heap(io.BytesIO(raw),len(raw))["summary"]["objects"],4)
    def test_unknown_subrecord_rejected(self):
        raw=hprof(unknown=True)
        with self.assertRaisesRegex(ValueError,"Unsupported HPROF heap subrecord"):heap(io.BytesIO(raw),len(raw))
    def test_truncated_and_missing_end(self):
        for raw in (hprof()[:-1],hprof(end=False),hprof()[:12]):
            with self.assertRaises(ValueError):heap(io.BytesIO(raw),len(raw))
    def test_invalid_header(self):
        raw=b"not a heap dump\0"+bytes(24)
        with self.assertRaises(ValueError):heap(io.BytesIO(raw),len(raw))
    def test_false_length_or_empty(self):
        raw=hprof()
        with self.assertRaises(ValueError):heap(io.BytesIO(raw),len(raw)+200)
        with self.assertRaises(ValueError):heap(io.BytesIO(b""),0)
    def test_histogram(self):
        r=histogram(HISTOGRAM);self.assertEqual(r["summary"]["objects"],6100)
        self.assertEqual(r["summary"]["bytes"],1817600);self.assertTrue(r["summary"]["total_verified"])
        self.assertEqual(r["rows"][0]["name"],"byte[]")
    def test_histogram_wrong_total(self):
        with self.assertRaises(ValueError):histogram(HISTOGRAM.replace("1817600","1"))
        with self.assertRaises(ValueError):histogram(HISTOGRAM+"\n"+HISTOGRAM)
    def test_histogram_without_total(self):
        r=histogram("\n".join(HISTOGRAM.splitlines()[:-1]));self.assertFalse(r["summary"]["total_verified"])
    def test_utf16_text(self):
        raw=THREADS.encode("utf-16")
        self.assertEqual(analyze_stream("threads",io.BytesIO(raw),len(raw))["summary"]["threads"],6)


class IntegrationTests(unittest.TestCase):
    def test_cli(self):
        with tempfile.TemporaryDirectory(prefix="diag-test-",dir=Path.cwd()) as d:
            path=Path(d)/"sample.hprof";path.write_bytes(hprof())
            r=subprocess.run([sys.executable,"-m","javadiag","hprof",str(path),"--format","json"],capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["summary"]["objects"],4)
            r=subprocess.run([sys.executable,"-m","javadiag","hprof",str(path),"--output",str(path)],capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode,2)
    def test_local_api(self):
        with LocalServer(("127.0.0.1",0)) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            def request(method,path,data=None,headers=None):
                c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)
                h=headers or {}
                if data is not None:h={"Content-Type":"application/octet-stream","X-Java-Diagnostics":"1",**h}
                try:
                    c.request(method,path,data,h);r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
                finally:c.close()
            try:
                status,h,raw=request("GET","/");self.assertEqual(status,200);self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
                self.assertEqual(request("GET","/",headers={"Host":"evil.invalid"})[0],403)
                self.assertEqual(request("POST","/api/analyze/threads",THREADS.encode(),{"Origin":"https://evil.invalid"})[0],403)
                self.assertEqual(request("POST","/api/analyze/threads",THREADS.encode(),{"X-Java-Diagnostics":"0"})[0],415)
                r=request("POST","/api/analyze/threads",THREADS.encode());self.assertEqual(r[0],200);self.assertEqual(json.loads(r[2])["summary"]["threads"],6)
                r=request("POST","/api/analyze/hprof",hprof());self.assertEqual(r[0],200);self.assertEqual(json.loads(r[2])["summary"]["objects"],4)
                self.assertEqual(request("POST","/api/analyze/threads",b"not a dump")[0],422)
                r=request("GET","/api/demo/histogram");self.assertTrue(json.loads(r[2])["synthetic"])
            finally:server.shutdown();t.join()


if __name__=="__main__":unittest.main()
