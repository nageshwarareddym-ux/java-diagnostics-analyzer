// Synthetic JVM fixture. No company data or external services.
import java.lang.management.ManagementFactory;
import com.sun.management.HotSpotDiagnosticMXBean;

class HeapFixture {
    static final byte[][] PAYLOAD = new byte[16][];
    public static void main(String[] args) throws Exception {
        for (int i = 0; i < PAYLOAD.length; i++) PAYLOAD[i] = new byte[4096];
        HotSpotDiagnosticMXBean bean = ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class);
        bean.dumpHeap(args[0], true);
    }
}
