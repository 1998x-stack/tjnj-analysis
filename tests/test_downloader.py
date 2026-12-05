import argparse
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tjnj.download.shanghai import Crawler


class Handler(BaseHTTPRequestHandler):
    files = {
        '/tjnj/tjnj2025.htm': '<html><a href="nj25.htm?d1=2025tjnj/C0105.htm">表1.5 示例</a><a href="2025tjnj/bundle.zip">光盘镜像</a><a href="https://example.org/foo.htm">外站</a></html>',
        '/tjnj/nj25.htm': '<html><script src="2025tjnj/view.js"></script></html>',
        '/tjnj/2025tjnj/view.js': 'var x="/tjnj/2025tjnj/style.css";',
        '/tjnj/2025tjnj/style.css': 'body{background:url(pic.png)}',
        '/tjnj/2025tjnj/pic.png': b'PNG fixture',
        '/tjnj/2025tjnj/C0105.htm': '<html><body></body></html>',
        '/tjnj/2025tjnj/C01/C0105B.htm': '<html><table><tr><td>year</td><td>GDP</td></tr><tr><td>2024</td><td>42</td></tr></table></html>',
        '/tjnj/2025tjnj/bundle.zip': b'PK\x03\x04fixture',
    }

    def do_GET(self):
        if self.path not in self.files:
            self.send_error(404)
            return
        b = self.files[self.path]
        b = b.encode() if isinstance(b, str) else b
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if self.path.endswith('.htm') else 'application/octet-stream')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *args):
        pass


class TestDownloader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def args(self, **kw):
        defaults = dict(delay=0, timeout=2, retries=0, refresh=False, no_archive=False, limit=0)
        defaults.update(kw)
        return argparse.Namespace(**defaults)

    def test_crawl_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            s = Crawler(2025, d, self.args(), self.base).run()
            self.assertEqual(s['status'], 'LINKED_CRAWL_OK')
            self.assertEqual(s['catalog_tables'], 1)
            self.assertEqual(s['unresolved_tables'], 0)
            root = Path(d) / '2025'
            table = root / 'raw/tjnj/2025tjnj/C01/C0105B.htm'
            self.assertTrue(table.exists())
            self.assertTrue((root / 'raw/tjnj/2025tjnj/pic.png').exists())
            self.assertTrue((root / 'raw/tjnj/2025tjnj/bundle.zip').exists())
            s2 = Crawler(2025, d, self.args(), self.base).run()
            self.assertEqual(s2['cached'], s['successful'])
            self.assertEqual(s2['status'], 'LINKED_CRAWL_OK')
            table.write_text('corrupt')
            s3 = Crawler(2025, d, self.args(), self.base).run()
            self.assertEqual(s3['cached'], s['successful'] - 1)

    def test_unavailable_year(self):
        with tempfile.TemporaryDirectory() as d:
            s = Crawler(2026, d, self.args(), self.base).run()
            self.assertEqual(s['status'], 'ENTRY_UNAVAILABLE')

    def test_no_archive_and_limit(self):
        with tempfile.TemporaryDirectory() as d:
            s = Crawler(2025, d, self.args(no_archive=True, limit=1), self.base).run()
            self.assertEqual(s['status'], 'PARTIAL')
            s = Crawler(2025, d, self.args(no_archive=True), self.base).run()
            self.assertEqual(s['status'], 'LINKED_CRAWL_OK')
            self.assertFalse((Path(d) / '2025/raw/tjnj/2025tjnj/bundle.zip').exists())

    def test_archive_is_deferred(self):
        with tempfile.TemporaryDirectory() as d:
            crawler = Crawler(2025, d, self.args(), self.base)
            order = []
            fetch = crawler.fetch

            def track(url):
                order.append(url)
                return fetch(url)

            crawler.fetch = track
            with self.assertLogs(level="INFO") as logs:
                summary = crawler.run()
            self.assertEqual(summary["status"], "LINKED_CRAWL_OK")
            self.assertTrue(order[-1].endswith("bundle.zip"))
            self.assertTrue(any("GET attempt" in line for line in logs.output))
            self.assertTrue(any("archives queued" in line for line in logs.output))
