import sys
import threading
import unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import AsyncMock, patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

import website_inspector_mcp as inspector


class WebsiteInspectorUnitTests(unittest.TestCase):
    def test_safe_url_keeps_route_parameters_for_navigation(self) -> None:
        self.assertEqual(
            inspector._safe_url("https://example.com/events?id=42#seats"),
            "https://example.com/events?id=42#seats",
        )

    def test_report_url_redacts_query_and_fragment(self) -> None:
        self.assertEqual(
            inspector._redact_url("https://example.com/events?token=secret#seats"),
            "https://example.com/events",
        )

    def test_safe_url_rejects_non_http_and_embedded_credentials(self) -> None:
        for value in ("file:///etc/passwd", "ftp://example.com", "https://user:pass@example.com"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                inspector._safe_url(value)

    def test_project_profile_rejects_paths_outside_workspace(self) -> None:
        with self.assertRaises(ValueError):
            inspector._local_project_profile("../")

    def test_detects_known_asset_technology(self) -> None:
        technologies = inspector._technology_report(
            {
                "scriptSources": ["https://cdn.example.com/_next/static/chunk.js"],
                "stylesheetSources": [],
                "title": "Example",
                "hasNextRoot": False,
                "hasNuxtRoot": False,
            }
        )
        self.assertEqual(technologies[0]["name"], "Next.js")


class WebsiteInspectorStdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_hosts_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            await inspector._assert_public_url("http://127.0.0.1")

    async def test_stdio_server_registers_all_tools_and_handles_call(self) -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["website_inspector_mcp.py"],
            cwd=str(TOOL_DIR),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                self.assertEqual(
                    {tool.name for tool in tools.tools},
                    {
                        "analyze_website",
                        "detect_technologies",
                        "inspect_pages",
                        "inspect_interactions",
                        "capture_screenshot",
                        "extract_design_system",
                        "analyze_user_flows",
                        "compare_projects",
                    },
                )
                result = await session.call_tool(
                    "inspect_pages", arguments={"url": "https://example.com", "max_pages": 9}
                )
                self.assertTrue(result.isError)

    async def test_browser_reads_hydrated_dom_without_form_values(self) -> None:
        class FixtureHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                body = b"""<!doctype html>
                <html><head><title>Fixture</title></head><body>
                <main id="app"></main>
                <form><label for="secret">Access code</label>
                  <input id="secret" value="sensitive-test-value"></form>
                <script>
                  document.querySelector('#app').innerHTML = '<h1>Hydrated content</h1>';
                  setTimeout(() => fetch('/submit', {
                    method: 'POST', body: 'sensitive-test-value'
                  }).catch(() => {}), 50);
                </script>
                </body></html>"""
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(
                inspector, "_host_is_public", new=AsyncMock(return_value=True)
            ):
                async with inspector._browser_page(
                    f"http://127.0.0.1:{server.server_port}/"
                ) as browser_session:
                    snapshot = await inspector._page_snapshot(browser_session.page)
            self.assertEqual(snapshot["headings"][0]["text"], "Hydrated content")
            self.assertNotIn("sensitive-test-value", str(snapshot))
            self.assertEqual(len(browser_session.blocked_requests), 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
