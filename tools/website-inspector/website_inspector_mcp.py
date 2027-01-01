from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urljoin, urlsplit, urlunsplit

from mcp.server.fastmcp import FastMCP
from playwright.async_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Page,
    async_playwright,
)


ROOT_DIR = Path(__file__).resolve().parents[2]
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
NAVIGATION_TIMEOUT_MS = 25_000
ELEMENT_LIMIT = 80
REPORT_LIMIT = 100

mcp = FastMCP("Website Inspector")


@dataclass
class BrowserSession:
    browser: Browser
    context: BrowserContext
    page: Page
    blocked_requests: list[str]


def _safe_url(value: str) -> str:
    """Validate an unauthenticated public HTTP(S) URL."""
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except (AttributeError, ValueError) as exc:
        raise ValueError("Provide a valid public HTTP or HTTPS URL.") from exc

    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public HTTP and HTTPS URLs are supported.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs containing credentials are not allowed.")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("The URL contains an invalid port.")
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path or "/", parsed.query, parsed.fragment)
    )


async def _host_is_public(hostname: str) -> bool:
    try:
        address = ipaddress.ip_address(hostname.strip("[]"))
        return address.is_global
    except ValueError:
        pass

    try:
        results = await asyncio.wait_for(
            asyncio.to_thread(
                socket.getaddrinfo,
                hostname,
                None,
                type=socket.SOCK_STREAM,
            ),
            timeout=4,
        )
    except (OSError, asyncio.TimeoutError):
        return False
    return bool(results) and all(
        ipaddress.ip_address(result[4][0]).is_global for result in results
    )


async def _assert_public_url(value: str) -> str:
    clean_url = _safe_url(value)
    hostname = urlsplit(clean_url).hostname
    if hostname is None or not await _host_is_public(hostname):
        raise ValueError("The URL host is not publicly routable or could not be resolved.")
    return clean_url


def _redact_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        if not parsed.scheme or not parsed.hostname:
            return "<unavailable>"
        host = parsed.hostname
        if parsed.port is not None:
            host = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme, host, parsed.path or "/", "", ""))
    except ValueError:
        return "<unavailable>"


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return (slug[:64] or "website").strip("-")


def _write_report(tool_name: str, data: dict[str, Any]) -> str:
    report_dir = ARTIFACTS_DIR / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = report_dir / f"{stamp}-{_slug(tool_name)}.json"
    destination.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return str(destination)


async def _page_snapshot(page: Page) -> dict[str, Any]:
    return await page.evaluate(
        """() => {
          const cleanText = (value) => String(value || "")
            .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}/ig, "[redacted-email]");
          const text = (element) => cleanText(
            (element.innerText || element.textContent || "").replace(/\\s+/g, " ").trim()
          ).slice(0, 180);
          const labelFor = (element) => {
            const aria = element.getAttribute("aria-label");
            if (aria) return cleanText(aria).slice(0, 120);
            const labelledBy = element.getAttribute("aria-labelledby");
            if (labelledBy) {
              const label = labelledBy.split(/\\s+/)
                .map(id => document.getElementById(id)?.innerText || "")
                .join(" ").trim();
              if (label) return cleanText(label).slice(0, 120);
            }
            if (element.labels?.length) return text(element.labels[0]).slice(0, 120);
            return text(element).slice(0, 120);
          };
          const links = [...document.querySelectorAll("a[href]")]
            .slice(0, 150)
            .map(a => ({ text: text(a), href: a.href, rel: a.rel || "" }));
          const buttons = [...document.querySelectorAll(
            "button, input[type=button], input[type=submit], [role=button]"
          )].slice(0, 100).map(element => ({
            label: labelFor(element),
            role: element.getAttribute("role") || element.tagName.toLowerCase(),
            disabled: Boolean(element.disabled || element.getAttribute("aria-disabled") === "true"),
            type: element.type || ""
          }));
          const forms = [...document.forms].slice(0, 40).map(form => ({
            method: (form.method || "get").toLowerCase(),
            action: (() => {
              const action = new URL(form.action || location.href);
              action.search = "";
              action.hash = "";
              return action.href;
            })(),
            fields: [...form.querySelectorAll("input, select, textarea")]
              .slice(0, 40).map(field => ({
                type: field.type || field.tagName.toLowerCase(),
                label: labelFor(field),
                required: Boolean(field.required),
                autocomplete: field.autocomplete || ""
              }))
          }));
          const headings = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")]
            .slice(0, 100).map(h => ({
              level: Number(h.tagName.slice(1)),
              text: text(h)
            }));
          const landmarks = [...document.querySelectorAll(
            "header, nav, main, footer, aside, [role=banner], [role=navigation], [role=main]"
          )].slice(0, 60).map(element => ({
            tag: element.tagName.toLowerCase(),
            role: element.getAttribute("role") || "",
            label: cleanText(element.getAttribute("aria-label") || "").slice(0, 120)
          }));
          return {
            title: cleanText(document.title).slice(0, 250),
            description: cleanText(
              document.querySelector('meta[name="description"]')?.content || ""
            ).slice(0, 500),
            language: document.documentElement.lang || "",
            headings,
            landmarks,
            links,
            buttons,
            forms,
            imageCount: document.images.length,
            scriptSources: [...document.scripts]
              .map(script => script.src).filter(Boolean).slice(0, 100),
            stylesheetSources: [...document.querySelectorAll('link[rel~="stylesheet"]')]
              .map(link => link.href).filter(Boolean).slice(0, 100),
            hasNextRoot: Boolean(document.querySelector("#__next")),
            hasNuxtRoot: Boolean(document.querySelector("#__nuxt"))
          };
        }"""
    )


@asynccontextmanager
async def _browser_page(value: str) -> AsyncIterator[BrowserSession]:
    target_url = await _assert_public_url(value)
    blocked_requests: list[str] = []
    playwright = await async_playwright().start()
    browser: Browser | None = None
    context: BrowserContext | None = None
    try:
        browser = await playwright.chromium.launch()
        context = await browser.new_context(
            viewport={"width": 1440, "height": 1000},
            accept_downloads=False,
        )
        page = await context.new_page()
        page.set_default_timeout(10_000)
        page.set_default_navigation_timeout(NAVIGATION_TIMEOUT_MS)

        async def guard_request(route: Any) -> None:
            request = route.request
            request_url = request.url
            parsed = urlsplit(request_url)
            if parsed.scheme not in {"http", "https"}:
                await route.continue_()
                return
            hostname = parsed.hostname
            if (
                request.method not in {"GET", "HEAD"}
                or hostname is None
                or parsed.username is not None
                or parsed.password is not None
                or not await _host_is_public(hostname)
            ):
                blocked_requests.append(_redact_url(request_url))
                await route.abort()
                return
            await route.continue_()

        await page.route("**/*", guard_request)
        await page.goto(target_url, wait_until="domcontentloaded")
        # A short settling window lets client-rendered pages hydrate without
        # waiting indefinitely for analytics, streaming, or long polling.
        await page.wait_for_timeout(900)
        yield BrowserSession(browser, context, page, blocked_requests)
    except PlaywrightError as exc:
        raise RuntimeError(
            f"Browser inspection failed for {_redact_url(target_url)}: {exc}"
        ) from exc
    finally:
        if context is not None:
            await context.close()
        if browser is not None:
            await browser.close()
        await playwright.stop()


def _technology_report(snapshot: dict[str, Any]) -> list[dict[str, str]]:
    sources = " ".join(
        snapshot["scriptSources"] + snapshot["stylesheetSources"]
    ).lower()
    checks: list[tuple[str, str, bool]] = [
        ("Next.js", "React-based framework", "_next/" in sources or snapshot["hasNextRoot"]),
        ("Nuxt", "Vue-based framework", "_nuxt/" in sources or snapshot["hasNuxtRoot"]),
        ("React", "JavaScript UI library", "react" in sources or snapshot["hasNextRoot"]),
        ("Vue.js", "JavaScript UI framework", "vue" in sources),
        ("Angular", "JavaScript application framework", "angular" in sources),
        ("Svelte", "JavaScript UI framework", "svelte" in sources),
        ("jQuery", "JavaScript library", "jquery" in sources),
        ("Bootstrap", "CSS component framework", "bootstrap" in sources),
        ("Tailwind CSS", "Utility-first CSS framework", "tailwind" in sources),
        ("WordPress", "Content management system", "wp-content" in sources),
        ("Webflow", "Website platform", "webflow" in sources),
        ("Shopify", "Commerce platform", "cdn.shopify.com" in sources),
        ("Google Tag Manager", "Analytics/tag management", "googletagmanager" in sources),
        ("Cloudflare", "CDN or edge platform", "cloudflare" in sources),
    ]
    return [
        {"name": name, "category": category, "evidence": "matched page assets or DOM"}
        for name, category, detected in checks
        if detected
    ]


def _report(tool_name: str, data: dict[str, Any]) -> dict[str, Any]:
    result = dict(data)
    result["report_path"] = _write_report(tool_name, result)
    return result


@mcp.tool()
async def analyze_website(url: str) -> dict[str, Any]:
    """Summarize a public website's page, content structure, and detected technologies."""
    async with _browser_page(url) as session:
        snapshot = await _page_snapshot(session.page)
        result = {
            "url": _redact_url(session.page.url),
            "status": "loaded",
            "title": snapshot["title"],
            "description": snapshot["description"][:500],
            "language": snapshot["language"],
            "headings": snapshot["headings"][:40],
            "links": len(snapshot["links"]),
            "buttons": len(snapshot["buttons"]),
            "forms": len(snapshot["forms"]),
            "images": snapshot["imageCount"],
            "technologies": _technology_report(snapshot),
            "blocked_unsafe_requests": len(session.blocked_requests),
        }
    return _report("analyze-website", result)


@mcp.tool()
async def detect_technologies(url: str) -> dict[str, Any]:
    """Identify technologies visible in public page markup, assets, and browser globals."""
    async with _browser_page(url) as session:
        snapshot = await _page_snapshot(session.page)
        extra = await session.page.evaluate(
            """() => ({
              generator: document.querySelector('meta[name="generator"]')?.content || "",
              globals: {
                React: typeof window.React !== "undefined" || !!document.querySelector("[data-reactroot], #__next"),
                Vue: typeof window.Vue !== "undefined" || !!document.querySelector("[data-v-app]"),
                Angular: typeof window.ng !== "undefined" || !!document.querySelector("[ng-version]"),
                jQuery: typeof window.jQuery !== "undefined"
              }
            })"""
        )
        detected = _technology_report(snapshot)
        for name, present in extra["globals"].items():
            if present and not any(item["name"] == name for item in detected):
                detected.append(
                    {"name": name, "category": "browser-detected library", "evidence": "global or DOM marker"}
                )
        if extra["generator"]:
            detected.append(
                {
                    "name": extra["generator"][:120],
                    "category": "HTML generator metadata",
                    "evidence": "meta[name=generator]",
                }
            )
        result = {
            "url": _redact_url(session.page.url),
            "technologies": detected,
            "script_sources": [_redact_url(item) for item in snapshot["scriptSources"]],
            "stylesheet_sources": [_redact_url(item) for item in snapshot["stylesheetSources"]],
            "blocked_unsafe_requests": len(session.blocked_requests),
        }
    return _report("detect-technologies", result)


async def _inspect_page(url: str) -> dict[str, Any]:
    async with _browser_page(url) as session:
        snapshot = await _page_snapshot(session.page)
        return {
            "url": _redact_url(session.page.url),
            "title": snapshot["title"],
            "description": snapshot["description"][:500],
            "headings": snapshot["headings"][:60],
            "landmarks": snapshot["landmarks"],
            "links": [
                {**link, "href": _redact_url(link["href"])}
                for link in snapshot["links"][:ELEMENT_LIMIT]
            ],
            "image_count": snapshot["imageCount"],
            "blocked_unsafe_requests": len(session.blocked_requests),
        }


@mcp.tool()
async def inspect_pages(url: str, max_pages: int = 1) -> dict[str, Any]:
    """Inspect one to eight same-origin pages without submitting forms or clicking controls."""
    if not 1 <= max_pages <= 8:
        raise ValueError("max_pages must be between 1 and 8.")
    start_url = await _assert_public_url(url)
    origin = urlsplit(start_url)
    queue = [start_url]
    visited: set[str] = set()
    pages: list[dict[str, Any]] = []
    while queue and len(pages) < max_pages:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        page_data = await _inspect_page(current)
        pages.append(page_data)
        for link in page_data["links"]:
            candidate_url = urljoin(current, link["href"])
            parsed = urlsplit(candidate_url)
            if (
                parsed.scheme not in {"http", "https"}
                or parsed.hostname != origin.hostname
                or parsed.port != origin.port
            ):
                continue
            try:
                candidate = _safe_url(candidate_url)
            except ValueError:
                continue
            parsed = urlsplit(candidate)
            if (
                parsed.scheme == origin.scheme
                and parsed.hostname == origin.hostname
                and parsed.port == origin.port
                and candidate not in visited
                and candidate not in queue
            ):
                queue.append(candidate)
    return _report(
        "inspect-pages",
        {"pages_inspected": len(pages), "pages": pages},
    )


@mcp.tool()
async def inspect_interactions(url: str) -> dict[str, Any]:
    """List visible controls and form field metadata without reading values or interacting."""
    async with _browser_page(url) as session:
        snapshot = await _page_snapshot(session.page)
        return _report(
            "inspect-interactions",
            {
                "url": _redact_url(session.page.url),
                "buttons": snapshot["buttons"][:ELEMENT_LIMIT],
                "forms": snapshot["forms"][:40],
                "navigation_links": [
                    {**item, "href": _redact_url(item["href"])}
                    for item in snapshot["links"]
                    if item["text"] or item["rel"]
                ][:ELEMENT_LIMIT],
                "note": "Controls were identified only; none were clicked and no form was submitted.",
                "blocked_unsafe_requests": len(session.blocked_requests),
            },
        )


@mcp.tool()
async def capture_screenshot(
    url: str, full_page: bool = True, viewport_width: int = 1440, viewport_height: int = 1000
) -> dict[str, Any]:
    """Save a screenshot of a public page under this tool's artifacts/screenshots directory."""
    if not 640 <= viewport_width <= 2560 or not 480 <= viewport_height <= 2000:
        raise ValueError("Viewport dimensions must be between 640x480 and 2560x2000.")
    async with _browser_page(url) as session:
        await session.page.set_viewport_size(
            {"width": viewport_width, "height": viewport_height}
        )
        screenshot_dir = ARTIFACTS_DIR / "screenshots"
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        filename = f"{stamp}-{_slug(urlsplit(session.page.url).hostname or 'website')}.png"
        destination = screenshot_dir / filename
        await session.page.screenshot(
            path=str(destination),
            full_page=full_page,
            animations="disabled",
            timeout=NAVIGATION_TIMEOUT_MS,
        )
        return _report(
            "capture-screenshot",
            {
                "url": _redact_url(session.page.url),
                "screenshot_path": str(destination),
                "full_page": full_page,
                "viewport": {"width": viewport_width, "height": viewport_height},
                "blocked_unsafe_requests": len(session.blocked_requests),
            },
        )


@mcp.tool()
async def extract_design_system(url: str) -> dict[str, Any]:
    """Sample computed colors, typography, spacing, borders, and common component styles."""
    async with _browser_page(url) as session:
        design = await session.page.evaluate(
            """() => {
              const selectors = [
                "body", "header", "nav", "main", "footer", "h1", "h2",
                "p", "a", "button", "input", "select", "textarea",
                "[class*=card]", "[class*=button]", "[class*=modal]"
              ];
              const elements = [];
              for (const selector of selectors) {
                for (const element of document.querySelectorAll(selector)) {
                  if (elements.length >= 500) break;
                  if (element.getClientRects().length) elements.push(element);
                }
              }
              const counts = (values) => Object.entries(values)
                .sort((a,b) => b[1] - a[1]).slice(0, 20)
                .map(([value,count]) => ({value,count}));
              const aggregate = { colors: {}, backgrounds: {}, fonts: {}, sizes: {}, spacing: {}, radii: {}, shadows: {} };
              for (const element of elements) {
                const style = getComputedStyle(element);
                const add = (bucket, value) => {
                  if (value && value !== "none" && value !== "normal" &&
                      value !== "rgba(0, 0, 0, 0)" && value !== "transparent") {
                    aggregate[bucket][value] = (aggregate[bucket][value] || 0) + 1;
                  }
                };
                add("colors", style.color);
                add("backgrounds", style.backgroundColor);
                add("fonts", style.fontFamily);
                add("sizes", style.fontSize);
                add("spacing", `padding:${style.padding}`);
                add("spacing", `margin:${style.margin}`);
                add("radii", style.borderRadius);
                add("shadows", style.boxShadow);
              }
              return {
                sample_count: elements.length,
                colors: counts(aggregate.colors),
                background_colors: counts(aggregate.backgrounds),
                fonts: counts(aggregate.fonts),
                font_sizes: counts(aggregate.sizes),
                spacing: counts(aggregate.spacing),
                border_radii: counts(aggregate.radii),
                shadows: counts(aggregate.shadows)
              };
            }"""
        )
        design["url"] = _redact_url(session.page.url)
        design["blocked_unsafe_requests"] = len(session.blocked_requests)
        return _report("extract-design-system", design)


def _flow_kind(text: str, href: str) -> str:
    value = f"{text} {href}".lower()
    for kind, terms in (
        ("ticket-purchase", ("ticket", "checkout", "buy", "purchase", "seat", "booking", "reserve")),
        ("account", ("sign-in", "signin", "login", "register", "account")),
        ("event-discovery", ("event", "schedule", "calendar", "show")),
        ("contact-or-support", ("contact", "support", "help", "faq")),
    ):
        if any(term in value for term in terms):
            return kind
    return "general-navigation"


@mcp.tool()
async def analyze_user_flows(url: str, max_pages: int = 6) -> dict[str, Any]:
    """Infer likely navigation and purchase flows from same-origin links and page structure."""
    if not 1 <= max_pages <= 8:
        raise ValueError("max_pages must be between 1 and 8.")
    inspected = await inspect_pages(url, max_pages)
    pages = inspected["pages"]
    flows: dict[str, list[dict[str, str]]] = {}
    for page in pages:
        for link in page["links"]:
            kind = _flow_kind(link["text"], link["href"])
            if kind != "general-navigation":
                flows.setdefault(kind, []).append(
                    {
                        "from": page["url"],
                        "label": link["text"][:120],
                        "destination": _redact_url(link["href"]),
                    }
                )
    return _report(
        "analyze-user-flows",
        {
            "pages_analyzed": len(pages),
            "likely_flows": flows,
            "page_steps": [
                {
                    "url": page["url"],
                    "title": page["title"],
                    "headings": page["headings"][:12],
                    "navigation_count": len(page["links"]),
                }
                for page in pages
            ],
            "method": "Heuristic link and page-structure analysis; no controls were activated.",
        },
    )


def _local_project_profile(project_path: str) -> dict[str, Any]:
    if Path(project_path).is_absolute():
        raise ValueError("project_path must be relative to the workspace root.")
    root = (ROOT_DIR / project_path).resolve()
    try:
        root.relative_to(ROOT_DIR)
    except ValueError as exc:
        raise ValueError("project_path must remain inside the workspace root.") from exc
    if not root.is_dir():
        raise ValueError("project_path must point to a directory inside the workspace.")

    allowed_extensions = {".html", ".css", ".js", ".jsx", ".ts", ".tsx"}
    files: list[Path] = []
    for candidate in root.rglob("*"):
        if len(files) >= 80:
            break
        if any(part.startswith(".") or part in {"node_modules", "dist", "build"} for part in candidate.parts):
            continue
        try:
            candidate.resolve().relative_to(root)
        except (OSError, ValueError):
            continue
        if candidate.is_file() and candidate.suffix.lower() in allowed_extensions:
            try:
                if candidate.stat().st_size <= 256_000:
                    files.append(candidate)
            except OSError:
                continue

    css_text = "\n".join(
        file.read_text(encoding="utf-8", errors="ignore")
        for file in files
        if file.suffix.lower() == ".css"
    )
    html_text = "\n".join(
        file.read_text(encoding="utf-8", errors="ignore")
        for file in files
        if file.suffix.lower() in {".html", ".jsx", ".tsx"}
    )
    colors = Counter(
        value.lower()
        for value in re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]{1,60}\)", css_text)
    )
    font_families = sorted(
        {
            value.strip(" '\"")
            for value in re.findall(r"font-family\s*:\s*([^;}{]+)", css_text, re.I)
        }
    )[:30]
    spacing = Counter(
        value.lower()
        for value in re.findall(
            r"(?:padding|margin|gap)(?:-[a-z]+)?\s*:\s*([^;}{]+)", css_text, re.I
        )
    )
    components = {
        "buttons": len(re.findall(r"<button\b|role=[\"']button", html_text, re.I)),
        "forms": len(re.findall(r"<form\b", html_text, re.I)),
        "navigation": len(re.findall(r"<nav\b|role=[\"']navigation", html_text, re.I)),
        "headings": len(re.findall(r"<h[1-6]\b", html_text, re.I)),
    }
    return {
        "project_path": str(root.relative_to(ROOT_DIR)),
        "files_analyzed": len(files),
        "components": components,
        "colors": [{"value": value, "count": count} for value, count in colors.most_common(30)],
        "font_families": font_families,
        "spacing_values": [
            {"value": value, "count": count} for value, count in spacing.most_common(30)
        ],
    }


@mcp.tool()
async def compare_projects(
    reference_url: str, project_path: str = "frontend"
) -> dict[str, Any]:
    """Compare a reference site's design and controls with local HTML/CSS in a workspace folder."""
    reference_task = extract_design_system(reference_url)
    reference = await reference_task
    local = _local_project_profile(project_path)
    return _report(
        "compare-projects",
        {
            "reference": reference,
            "local_project": local,
            "comparison": {
                "reference_color_samples": len(reference["colors"]),
                "local_color_tokens": len(local["colors"]),
                "reference_font_samples": len(reference["fonts"]),
                "local_font_families": len(local["font_families"]),
                "reference_components_sampled": reference["sample_count"],
                "local_component_counts": local["components"],
            },
            "note": "This comparison is read-only and heuristic; it does not modify project files.",
        },
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
