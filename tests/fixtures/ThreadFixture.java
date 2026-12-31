// Synthetic JVM fixture. Creates a deliberate deadlock inside this throwaway process only.
import java.util.concurrent.CountDownLatch;

class ThreadFixture {
    static final Object A = new Object();
    static final Object B = new Object();
    static final CountDownLatch LOCKED = new CountDownLatch(2);

    static void hold(Object first, Object second) {
        synchronized (first) {
            LOCKED.countDown();
            try {
                LOCKED.await();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return;
            }
            synchronized (second) { }
        }
    }

    public static void main(String[] args) throws Exception {
        Thread a = new Thread(() -> hold(A, B), "synthetic-deadlock-A");
        Thread b = new Thread(() -> hold(B, A), "synthetic-deadlock-B");
        a.start();
        b.start();
        LOCKED.await();
        Thread.sleep(250);
        System.out.println("FIXTURE_READY");
        System.out.flush();
        Thread.sleep(60_000);
    }
}
