import time
from dataclasses import dataclass
from typing import Any, Optional

from playwright.sync_api import Locator, TimeoutError as PlaywrightTimeoutError, sync_playwright


class By:
    XPATH = "xpath"
    CLASS_NAME = "class_name"
    TAG_NAME = "tag_name"
    ID = "id"
    CSS_SELECTOR = "css"


def _to_selector(by: str, value: str) -> str:
    if by == By.XPATH:
        return f"xpath={value}"
    if by == By.ID:
        return f"#{value}"
    if by == By.TAG_NAME:
        return value
    if by == By.CLASS_NAME:
        if value.startswith((".", "#", "xpath=")):
            return value
        if "." in value:
            return f".{value}"
        return f".{value}"
    if by == By.CSS_SELECTOR:
        return value
    return value


@dataclass
class BrowserElement:
    _locator: Locator

    @property
    def text(self) -> str:
        return self._locator.inner_text()

    def click(self) -> None:
        self._locator.click()

    def send_keys(self, text: str) -> None:
        self._locator.fill(text)

    def get_attribute(self, name: str) -> Optional[str]:
        return self._locator.get_attribute(name)

    @property
    def screenshot_as_png(self) -> bytes:
        return self._locator.screenshot(type="png")

    def find_element(self, by: str, value: str) -> "BrowserElement":
        return BrowserElement(self._locator.locator(_to_selector(by, value)).first)

    def find_elements(self, by: str, value: str) -> list["BrowserElement"]:
        loc = self._locator.locator(_to_selector(by, value))
        count = loc.count()
        return [BrowserElement(loc.nth(i)) for i in range(count)]


class BrowserDriver:
    def __init__(self, *, playwright: Any, browser: Any, context: Any, page: Any):
        self._playwright = playwright
        self._browser = browser
        self._context = context
        self.page = page

    @property
    def current_url(self) -> str:
        return self.page.url

    def implicitly_wait(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def maximize_window(self) -> None:
        return None

    def get(self, url: str) -> None:
        self.page.goto(url, wait_until="domcontentloaded")

    def refresh(self) -> None:
        self.page.reload(wait_until="domcontentloaded")

    def quit(self) -> None:
        try:
            self._context.close()
        finally:
            try:
                self._browser.close()
            finally:
                self._playwright.stop()

    def execute_script(self, script: str, *args: Any) -> Any:
        if script.strip() == "arguments[0].click();" and args:
            el = args[0]
            if isinstance(el, BrowserElement):
                el.click()
                return None
        s = script.strip()
        if s.startswith("return "):
            expr = s[len("return ") :].strip()
            if expr.endswith(";"):
                expr = expr[:-1]
            return self.page.evaluate(expr)
        return self.page.evaluate(f"() => {{ {script} }}")

    def find_element(self, by: str, value: str) -> BrowserElement:
        return BrowserElement(self.page.locator(_to_selector(by, value)).first)

    def find_elements(self, by: str, value: str) -> list[BrowserElement]:
        loc = self.page.locator(_to_selector(by, value))
        count = loc.count()
        return [BrowserElement(loc.nth(i)) for i in range(count)]

    def wait_for_selector(self, by: str, value: str, *, state: str, timeout: float) -> None:
        self.page.locator(_to_selector(by, value)).first.wait_for(state=state, timeout=timeout * 1000)

    @classmethod
    def launch(
        cls,
        *,
        headless: bool,
        args: list[str],
        user_agent: Optional[str],
        executable_path: Optional[str],
        default_timeout_s: float,
    ) -> "BrowserDriver":
        pw = sync_playwright().start()
        browser = pw.chromium.launch(
            headless=headless,
            args=args,
            executable_path=executable_path,
        )
        context = browser.new_context(
            viewport=None,
            user_agent=user_agent,
            locale="zh-CN",
        )
        page = context.new_page()
        page.set_default_timeout(default_timeout_s * 1000)
        page.set_default_navigation_timeout(default_timeout_s * 3000)
        return cls(playwright=pw, browser=browser, context=context, page=page)


class EC:
    @staticmethod
    def visibility_of_element_located(locator: tuple[str, str]):
        def _fn(driver: BrowserDriver, timeout: float):
            by, value = locator
            driver.wait_for_selector(by, value, state="visible", timeout=timeout)
            return driver.find_element(by, value)

        return _fn

    @staticmethod
    def presence_of_element_located(locator: tuple[str, str]):
        def _fn(driver: BrowserDriver, timeout: float):
            by, value = locator
            driver.wait_for_selector(by, value, state="attached", timeout=timeout)
            return driver.find_element(by, value)

        return _fn

    @staticmethod
    def invisibility_of_element_located(locator: tuple[str, str]):
        def _fn(driver: BrowserDriver, timeout: float):
            by, value = locator
            try:
                driver.wait_for_selector(by, value, state="hidden", timeout=timeout)
            except PlaywrightTimeoutError:
                return False
            return True

        return _fn

    @staticmethod
    def element_to_be_clickable(element: BrowserElement):
        def _fn(_driver: BrowserDriver, timeout: float):
            try:
                element._locator.wait_for(state="visible", timeout=timeout * 1000)
            except PlaywrightTimeoutError:
                return False
            return element

        return _fn

    @staticmethod
    def visibility_of(element: BrowserElement):
        def _fn(_driver: BrowserDriver, timeout: float):
            element._locator.wait_for(state="visible", timeout=timeout * 1000)
            return element

        return _fn

    @staticmethod
    def text_to_be_present_in_element(locator: tuple[str, str], text_: str):
        def _fn(driver: BrowserDriver, timeout: float):
            by, value = locator
            deadline = time.time() + timeout
            while time.time() < deadline:
                try:
                    if text_ in driver.find_element(by, value).text:
                        return True
                except Exception:
                    pass
                time.sleep(0.2)
            raise PlaywrightTimeoutError(f"text not found: {text_}")

        return _fn


class WebDriverWait:
    def __init__(self, driver: BrowserDriver, timeout: float):
        self._driver = driver
        self._timeout = timeout

    def until(self, method):
        result = method(self._driver, self._timeout)
        if not result:
            raise PlaywrightTimeoutError("wait timeout")
        return result
