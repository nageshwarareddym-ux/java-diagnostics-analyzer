# Java Diagnostics Analyzer

A local-first, open-source tool for analyzing captured Java thread dumps, binary HPROF heap dumps, and JVM class histograms. Built for middleware administrators working with JBoss EAP, WildFly, Spring Boot, Tomcat, and other HotSpot-based Java services.

**No JVM attachment, dump collection, or cloud upload.** Python 3.10+ and a modern browser are sufficient; a Java installation is not required to analyze existing files.

## Quick start

```bash
git clone https://github.com/nageshwarareddym-ux/java-diagnostics-analyzer.git
cd java-diagnostics-analyzer
python -m javadiag serve
```

Open [http://127.0.0.1:8772](http://127.0.0.1:8772). On Windows, substitute `py` for `python` if needed. Select **Thread dumps** or **Heap analysis**, choose a captured file, then **Analyze file**. Load the synthetic example to try both dashboards without supplying real diagnostics.

The dashboard streams selected files to the local loopback web process. It does not write copies to disk or send them to an external service. Results are held in browser memory until cleared or the page is closed; JSON/CSV exports are explicit local downloads. Diagnostic content and reports can include sensitive class, method and thread names. Keep them private.

## Thread dump analysis

Supported input: one traditional HotSpot `jstack` or `jcmd Thread.print -l` text capture (UTF-8 or BOM-marked UTF-16), up to 32 MiB and 20,000 recognized thread records.

- Count explicit Java states: RUNNABLE, BLOCKED, WAITING, TIMED_WAITING, NEW, TERMINATED and UNKNOWN.
- Detect explicit JVM deadlock summaries and infer candidate wait-for cycles from uniquely identified monitor/ownable-synchronizer ownership.
- Identify contention observations and likely owners.
- Group repeated signatures using state and the first five available method frames.
- Categorize likely network/I/O, database/datasource, monitor contention, executor waiting, and other states using simple method-name heuristics.
- Search, filter, and inspect retained method frames, then export JSON or CSV.

The parser excludes monitor ownership released by Object.wait, omits ambiguous owners, and does not infer a wait-for edge for an unowned park. Inferred cycles are candidates, not proof that every JVM lock is captured. An absent JVM deadlock summary is reported as **Not reported**, not as a verified zero. A RUNNABLE thread can be doing native I/O; one snapshot cannot establish CPU consumption, thread starvation duration, or the cause of a hang. Native-only threads without an explicit Java state are UNKNOWN. Method frames are retained without source line numbers (up to 20 per thread). Raw monitor addresses are used transiently for analysis but not exported. Traditional HotSpot text only: IBM/OpenJ9 javacore, new virtual-thread JSON dumps, multiple captures in one file and other formats are not supported.

## Heap analysis

Two independent formats are available.

| Format | What the analyzer measures |
| --- | --- |
| Binary HPROF | Count of recorded instances, object arrays and primitive arrays; serialized field/element payload bytes per class/kind |
| JVM class histogram | Reported instance counts and bytes per class, with optional Total-line verification |

### HPROF details

The streaming reader supports uncompressed HotSpot HPROF versions 1.0.1, 1.0.2 and 1.0.3 with 4- or 8-byte IDs, one monolithic or segmented heap dump, class definitions and the supported object/array records. It reads record headers and bounded metadata, and reads/discards field and array payload in chunks. It does not build an object-reference graph or return raw object values or identifiers. Class names are aggregated by display name and object kind; different class loaders may share a group. Unresolved class names are labeled and counted. Unsupported heap subrecords or truncated files fail rather than returning misleading partial evidence.

**Important:** HPROF payload bytes are not actual shallow heap size or retained size. They exclude object headers, padding, class/static metadata, native memory, and reachability/retained graph analysis. Counts are records in the dump, not allocation rates. This version is a class/array census, not a replacement for Eclipse MAT or other full heap profilers. A large class or rising count alone does not demonstrate a memory leak.

Limits: 8 GiB CLI input, 2 GiB loopback browser input, at most 500,000 symbol/class-mapping entries per map, 64 MiB symbol bytes, 200,000 class definitions/distinct counted class-kinds and 5,000 displayed/exported largest class/kind groups. Summary totals include all recognized groups, including ones beyond the displayed limit. The parser is bounded but large files may require substantial time and memory. Gzip-compressed, Android-specific/unsupported subrecords, multi-snapshot dumps, corrupt files and larger inputs are unsupported. Metadata names are shortened for display.

### Text histogram

Use a single captured class histogram from `jcmd GC.class_histogram` or `jmap -histo` (up to 32 MiB). A Total line, when present, must match row counts and bytes. If it is absent, the analyzer warns that completeness is not confirmed. The JVM-reported byte metric is distinct from HPROF serialized payload bytes; do not compare the two as though they measure the same quantity.

## CLI

```bash
python -m javadiag threads examples/thread-dump.txt
python -m javadiag histogram examples/class-histogram.txt
python -m javadiag hprof /path/to/private/heap.hprof --format json --output report.json
python -m javadiag threads /path/to/private/thread.txt --format csv --output report.csv
```

Formats: `summary` (default), `json`, `csv`. Exit 0 means analysis completed, even if the report found a deadlock; exit 2 indicates input, format or operational failure. Output must not overwrite the input file. Optional installation: `python -m pip install .`, then use `javadiag`.

### Obtaining diagnostics

Only collect diagnostics with authorization. JVM-specific diagnostic commands may pause or impact an application; heap dump creation can be costly, expose sensitive data, and consume substantial disk space. Follow your organization's change/incident procedures and check your JDK version's command availability before collecting production dumps. The analyzer never invokes these commands for you.

For an approved local test JVM, common HotSpot commands are:

```bash
jcmd <pid> Thread.print -l > threads.txt
jcmd <pid> GC.class_histogram > histogram.txt
jcmd <pid> GC.heap_dump /approved/private/location/heap.hprof
```

Consult the [Oracle Java troubleshooting guide](https://docs.oracle.com/en/java/javase/21/troubleshoot/troubleshooting-guide.pdf) for diagnostic command behavior and the [OpenJDK HotSpot HPROF implementation](https://code.googlesource.com/edge/openjdk/+/refs/heads/master/hotspot/src/share/vm/services/heapDumper.cpp) for the binary record structure.

## Safety and privacy

The dashboard binds to 127.0.0.1 only, with Host/Origin/custom-header checks, no telemetry, no cloud dependencies and no remote JVM commands. Do not reverse-proxy or expose it to other users. These protections are not multi-user authentication. Local process memory, diagnostic files, and downloaded reports may be sensitive. Do not commit real dumps, heap histograms, thread names or incident evidence to public GitHub repositories. Review exports before sharing. The sample files and Java fixture source are synthetic.

## Tests

```bash
python -m unittest discover -s tests -v
```

Automated tests cover deadlock reporting, wait-for inference, ambiguous ownership, monitor release, repeated stacks, 4/8-byte HPROF records, malformed inputs, histogram verification, API safeguards and CLI output. Tests need no JVM.

Optional real-JVM test (POSIX, JDK 17+ with source-file launcher):

```bash
python -m tests.jvm_check
```

This creates a temporary heap dump and captures a thread dump from a throwaway Java process with a synthetic deadlock; no external or live application is contacted. Files are removed after the test. OpenJDK 21 was validated in development.

Optional browser smoke test:

```bash
python -m pip install playwright
python -m playwright install chromium
python -m tests.browser_check
```

GitHub Actions includes Python integration, OpenJDK fixture, and browser jobs.

## Roadmap

- Compare multiple separate thread snapshots and independent class histograms over time.
- Additional JVM dump formats and richer JBoss/WildFly-specific thread classification.
- Improve large-file throughput, class-loader separation and version compatibility.
- Investigate optional retained-heap analysis with a bounded object graph, separate from this payload census.

[MIT License](LICENSE). Independent project, not affiliated with Java or middleware vendors.
