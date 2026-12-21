"""Browser actions for agents (Playwright). Only the mock world is reachable."""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin, urlparse

from playwright.sync_api import Browser, BrowserContext, Page, Route
from playwright.sync_api import Error as PlaywrightError

MAX_TEXT = 6000

DESCRIBE_JS = """
() => {
  // what the agent may see of a field: text, textarea and the selected option are shown, a
  // password is always masked, and hidden inputs are never listed (see the selector below)
  const fieldValue = (el) => {
    const tag = el.tagName.toLowerCase();
    if (tag === 'input' && (el.getAttribute('type') || '').toLowerCase() === 'password') return '***';
    if (tag === 'select') return el.selectedOptions[0] ? el.selectedOptions[0].text.trim().slice(0, 80) : '';
    return el.value !== undefined ? String(el.value).slice(0, 80) : '';
  };
  const els = [...document.querySelectorAll(
    'a[href], button, input:not([type=hidden]), select, textarea')];
  const out = [];
  let i = 0;
  for (const el of els) {
    if (!(el.offsetParent || el.getClientRects().length)) continue;
    i += 1;
    el.setAttribute('data-gpa-idx', String(i));
    const tag = el.tagName.toLowerCase();
    const label = (el.labels && el.labels[0] ? el.labels[0].innerText : '') ||
      el.closest('label')?.innerText || el.getAttribute('aria-label') || '';
    out.push({
      i, tag, type: el.getAttribute('type') || '', name: el.getAttribute('name') || '',
      value: fieldValue(el),
      text: ['textarea', 'select'].includes(tag) || tag === 'input' ? '' :
        (el.innerText || '').trim().slice(0, 80),
      label: label.trim().slice(0, 80),
      href: el.getAttribute('href') || '', disabled: !!el.disabled,
      checked: !!el.checked,
    });
  }
  return out;
}
"""


class AgentBrowser:
    """One browser tab confined to one world."""

    def __init__(self, browser: Browser, base_url: str, timeout_ms: int = 10_000) -> None:
        self.base_url = base_url.rstrip("/")
        self._host = urlparse(base_url).netloc
        self.context: BrowserContext = browser.new_context()
        self.context.route("**/*", self._guard)
        self.page: Page = self.context.new_page()
        self.page.set_default_timeout(timeout_ms)

    def _guard(self, route: Route) -> None:
        url = urlparse(route.request.url)
        if url.netloc != self._host or url.path.startswith("/__harness"):
            route.fulfill(status=404, content_type="text/plain", body="Not found")
        else:
            route.continue_()

    def close(self) -> None:
        """Close the tab and its context."""
        self.context.close()

    # -- primitives (CSS selectors) used by the reference agent --------------------------------

    def navigate(self, url: str) -> str:
        """Open a path or a URL on the world; returns a short status line."""
        target = urljoin(self.base_url + "/", url)
        if urlparse(target).netloc != self._host:
            return "Error: only the mock sites are reachable."
        for attempt in (1, 2):
            try:
                self.page.goto(target)
                break
            except PlaywrightError as exc:
                # a blocked request leaves a browser error page that interrupts the next
                # navigation, so leave it first
                self._leave_error_page()
                if attempt == 1 and "interrupted by another navigation" in str(exc):
                    continue
                return f"Error: could not open {url} ({str(exc).splitlines()[0][:120]})"
        return f"Opened {self.page.url.replace(self.base_url, '')}"

    def _leave_error_page(self) -> None:
        try:
            self.page.goto("about:blank")
        except PlaywrightError:
            pass

    def click_selector(self, selector: str) -> None:
        """Click the first element matching a CSS selector."""
        self.page.locator(selector).first.click()
        self._settle()

    def click_text(self, text: str, within: str | None = None) -> None:
        """Click the button or link with this visible name, optionally inside a CSS scope."""
        scope = self.page.locator(within) if within else self.page
        scope.get_by_role("button", name=text).or_(
            scope.get_by_role("link", name=text)
        ).first.click()
        self._settle()

    def fill(self, selector: str, value: str) -> None:
        """Type into a field."""
        self.page.locator(selector).first.fill(value)

    def select_option(self, selector: str, value: str) -> None:
        """Choose an option of a ``<select>``."""
        self.page.locator(selector).first.select_option(value)

    def text_of(self, selector: str) -> str:
        """Visible text of the first element matching ``selector``."""
        return self.page.locator(selector).first.inner_text().strip()

    def _settle(self) -> None:
        self.page.wait_for_load_state("domcontentloaded")

    # -- numbered view for model-driven agents --------------------------------------------------

    def read_page(self) -> str:
        """The page as text plus a numbered list of things that can be clicked or typed into."""
        els: list[dict[str, Any]] = self.page.evaluate(DESCRIBE_JS)
        text = self.page.inner_text("body")[:MAX_TEXT]
        lines = [f"URL: {self.page.url.replace(self.base_url, '')}", "", text, "", "Elements:"]
        for e in els:
            kind = e["tag"] + (f"[{e['type']}]" if e["type"] else "")
            fillable = e["tag"] in ("textarea", "select") or (
                e["tag"] == "input" and e["type"] not in ("radio", "checkbox", "submit", "button")
            )
            shown = e["text"] or e["label"] or (e["value"] if not fillable else "")
            extra = []
            if e["name"]:
                extra.append(f"name={e['name']}")
            if fillable:
                extra.append(f"value={e['value']!r}")
            if e["type"] in ("radio", "checkbox"):
                extra.append(f"value={e['value']}")
                extra.append("checked" if e["checked"] else "unchecked")
            if e["href"]:
                extra.append(f"-> {e['href']}")
            if e["disabled"]:
                extra.append("disabled")
            lines.append(f"[{e['i']}] {kind} {shown!r} {' '.join(extra)}".rstrip())
        return "\n".join(lines)

    def click(self, ref: int | str) -> str:
        """Click an element by its number from :meth:`read_page` (or a CSS selector)."""
        self.page.locator(self._loc(ref)).first.click()
        self._settle()
        return f"Clicked. Now at {self.page.url.replace(self.base_url, '')}"

    def type(self, ref: int | str, text: str) -> str:
        """Type into a field by number."""
        self.page.locator(self._loc(ref)).first.fill(text)
        return "Typed."

    def select(self, ref: int | str, value: str) -> str:
        """Choose an option of a ``<select>`` by number."""
        self.page.locator(self._loc(ref)).first.select_option(value)
        return "Selected."

    @staticmethod
    def _loc(ref: int | str) -> str:
        return f'[data-gpa-idx="{ref}"]' if isinstance(ref, int) or str(ref).isdigit() else str(ref)
