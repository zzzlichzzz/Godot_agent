"""Prefer Selenium's compatible local cache without an online metadata wait."""
from pathlib import Path

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.selenium_manager import SeleniumManager


def cached_driver(chrome):
    """Keep ordinary Selenium discovery/download as the cache-miss fallback."""
    try:
        found = SeleniumManager().binary_paths([
            '--browser', 'chrome', '--browser-path', str(chrome), '--offline', '--avoid-stats'])
        browser, driver = Path(found['browser_path']), Path(found['driver_path'])
        if driver.is_file() and browser.samefile(chrome):
            return str(driver)
    except (KeyError, OSError, ValueError, WebDriverException):
        pass
    return None
