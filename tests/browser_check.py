"""Optional browser smoke checks."""
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from javadiag.server import LocalServer
from javadiag.demo import THREADS
from tests.test_analysis import hprof


def main():
    with tempfile.TemporaryDirectory(prefix="diag-test-",dir=Path.cwd()) as directory:
        text=Path(directory)/"sample.txt";text.write_text(THREADS,encoding="utf-8")
        heap=Path(directory)/"sample.hprof";heap.write_bytes(hprof())
        with LocalServer(("127.0.0.1",0)) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch()
                    page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                    errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
                    page.goto(f"http://127.0.0.1:{server.server_port}/")
                    page.locator("#demo").click()
                    expect(page.locator("#source")).to_contain_text("Synthetic")
                    expect(page.locator("#stats")).to_contain_text("Candidate lock cycles")
                    expect(page.locator("#findings")).to_contain_text("Candidate cycle 1")
                    page.locator("#search").fill("payment-worker")
                    expect(page.locator("#page-info")).to_have_text("1–2 of 2")
                    page.locator("#file").set_input_files(str(text));page.locator("#analyze").click()
                    expect(page.locator("#source")).to_contain_text("sample.txt")
                    with page.expect_download() as download:page.locator("#csv").click()
                    assert download.value.suggested_filename.endswith(".csv")
                    page.locator("#tab-heap").click()
                    page.locator("#demo").click()
                    expect(page.locator("#source")).to_contain_text("histogram")
                    page.locator("#kind").select_option("hprof")
                    page.locator("#file").set_input_files(str(heap));page.locator("#analyze").click()
                    expect(page.locator("#source")).to_contain_text("Serialized payload bytes")
                    expect(page.locator("#table-body")).to_contain_text("example.Foo")
                    page.set_viewport_size({"width":390,"height":844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"Mobile layout overflow"
                    assert not errors,errors
                    browser.close()
            finally:server.shutdown();t.join()
    print("Browser smoke test passed")


if __name__=="__main__":main()
