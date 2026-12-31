"""Safe, explicitly synthetic samples."""
THREADS = '''2026-01-01 00:00:00
Full thread dump OpenJDK 64-Bit Server VM (synthetic):

"payment-worker-1" #11 prio=5 tid=0x1010 nid=0x101 BLOCKED
   java.lang.Thread.State: BLOCKED (on object monitor)
        at example.PaymentService.process(PaymentService.java:40)
        - waiting to lock <0xab02> (a java.lang.Object)
        - locked <0xab01> (a java.lang.Object)

"payment-worker-2" #12 prio=5 tid=0x1020 nid=0x102 BLOCKED
   java.lang.Thread.State: BLOCKED (on object monitor)
        at example.PaymentService.process(PaymentService.java:42)
        - waiting to lock <0xab01> (a java.lang.Object)
        - locked <0xab02> (a java.lang.Object)

"http-worker-1" #13 prio=5 tid=0x1030 nid=0x103 waiting
   java.lang.Thread.State: WAITING (parking)
        at java.util.concurrent.LinkedBlockingQueue.take(LinkedBlockingQueue.java:100)
        at java.util.concurrent.ThreadPoolExecutor.getTask(ThreadPoolExecutor.java:10)

"http-worker-2" #14 prio=5 tid=0x1040 nid=0x104 waiting
   java.lang.Thread.State: WAITING (parking)
        at java.util.concurrent.LinkedBlockingQueue.take(LinkedBlockingQueue.java:103)
        at java.util.concurrent.ThreadPoolExecutor.getTask(ThreadPoolExecutor.java:10)

"db-worker-1" #15 prio=5 tid=0x1050 nid=0x105 runnable
   java.lang.Thread.State: RUNNABLE
        at org.postgresql.jdbc.PgStatement.execute(PgStatement.java:100)
        at example.Repository.query(Repository.java:12)

"timer" #16 prio=5 tid=0x1060 nid=0x106 waiting
   java.lang.Thread.State: TIMED_WAITING (sleeping)
        at java.lang.Thread.sleep(Native Method)
        at example.Cleanup.run(Cleanup.java:17)

Found one Java-level deadlock:
Found 1 deadlock.
'''
HISTOGRAM = ''' num     #instances         #bytes  class name (module)
-------------------------------------------------------
   1:          1500        1228800  [B (java.base)
   2:          3000         288000  java.lang.String (java.base)
   3:           400         204800  example.PaymentEvent
   4:          1000          64000  java.util.HashMap$Node (java.base)
   5:           200          32000  [Ljava.lang.Object; (java.base)
Total          6100        1817600
'''
