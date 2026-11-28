import re
import pytest
from selenium import webdriver
from selenium.common.exceptions import ElementClickInterceptedException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


@pytest.fixture(scope="function")
def driver():
    """Launch a fresh Chrome browser via Selenium Manager for each test."""
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-notifications")

    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


def wait_for_element(driver, locator, timeout=15):
    """Explicit wait for an element to become visible."""
    return WebDriverWait(driver, timeout).until(
        EC.visibility_of_element_located(locator)
    )


def set_react_input(driver, element, value):
    """Scroll to and replace a React input value without fixed sleeps."""
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
    try:
        element.click()
    except ElementClickInterceptedException:
        # Focus directly if a WOWA banner or wrapper intercepts the mouse click
        driver.execute_script("arguments[0].focus();", element)
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.BACKSPACE)
    if value != "":
        element.send_keys(str(value))
    element.send_keys(Keys.TAB)


def click_button_by_text(driver, text, timeout=15):
    """Explicitly wait for a button with exact text and click it safely."""
    locator = (By.XPATH, f"//button[normalize-space(.)='{text}']")
    btn = WebDriverWait(driver, timeout).until(EC.presence_of_element_located(locator))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
    driver.execute_script("arguments[0].click();", btn)


def get_body_lines(driver):
    """Return non-empty visible text lines from the current page."""
    return [
        line.strip()
        for line in driver.find_element(By.TAG_NAME, "body").text.splitlines()
        if line.strip()
    ]


def parse_currency(text):
    """Convert formatted currency text like '$6,475.00' to a float."""
    cleaned = re.sub(r"[^0-9.\-]", "", text)
    if not cleaned:
        raise ValueError(f"Could not parse currency from: '{text}'")
    return float(cleaned)