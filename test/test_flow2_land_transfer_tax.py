from pathlib import Path
import pandas as pd
import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait

from conftest import (
    click_button_by_text,
    get_body_lines,
    parse_currency,
    set_react_input,
    wait_for_element,
)

LTT_URL = "https://wowa.ca/calculators/land-transfer-tax"
DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "land_transfer_tax_data.csv"

PROPERTY_VALUE_INPUT = (By.CSS_SELECTOR, "input[aria-label='Property value']")
PROVINCE_SELECT = (By.TAG_NAME, "select")


def load_ltt_data():
    """Load provincial and municipal land transfer tax scenarios from CSV."""
    return pd.read_csv(DATA_FILE).to_dict(orient="records")


@pytest.mark.parametrize("row", load_ltt_data(), ids=lambda r: r["case_id"])
def test_land_transfer_tax_data_driven(driver, row):
    """Flow 2 Data-Driven Test: verifies provincial brackets, Toronto MLTT rule, and closing total."""
    driver.get(LTT_URL)

    prop_input = wait_for_element(driver, PROPERTY_VALUE_INPUT)
    prov_select = wait_for_element(driver, PROVINCE_SELECT)

    set_react_input(driver, prop_input, int(row["property_value"]))
    Select(prov_select).select_by_visible_text(row["province"])

    # Select Toronto vs. Outside Toronto when testing Ontario
    location = str(row["location"]).strip()
    if location in ("Toronto", "Outside Toronto"):
        click_button_by_text(driver, location)

    click_button_by_text(driver, "Calculate")

    # Explicit wait until the calculated closing summary renders
    WebDriverWait(driver, 15).until(
        lambda d: "total due on closing" in d.find_element(By.TAG_NAME, "body").text.lower()
    )
    lines = get_body_lines(driver)
    lower_lines = [line.lower() for line in lines]

    total_idx = lower_lines.index("total due on closing")
    actual_total_due = next(
        parse_currency(line)
        for line in lines[total_idx + 1 : total_idx + 5]
        if line.startswith("$")
    )

    # Locate the provincial tax figure directly above "Total due on closing"
    window = lines[max(0, total_idx - 12) : total_idx]
    actual_provincial_tax = None
    for i, line in enumerate(window):
        low = line.lower()
        if "transfer tax" in low and "municipal" not in low and "total" not in low:
            for candidate in window[i + 1 : i + 4]:
                if candidate.startswith("$"):
                    actual_provincial_tax = parse_currency(candidate)
                    break
            if actual_provincial_tax is not None:
                break

    if actual_provincial_tax is None:
        actual_provincial_tax = actual_total_due

    expected_provincial = float(row["expected_provincial_tax"])
    expect_municipal = str(row["expect_municipal_tax"]).strip().lower() == "true"
    expected_min_total = float(row["expected_min_total"])

    # Assertion 1: Provincial marginal tax bracket calculation matches statutory amount
    assert abs(actual_provincial_tax - expected_provincial) <= 5.0, (
        f"[{row['case_id']}] Expected provincial tax ${expected_provincial} for {row['province']}, "
        f"got ${actual_provincial_tax}"
    )

    # Assertion 2: Toronto triggers Municipal LTT surcharge; Outside Toronto / BC do not
    if expect_municipal:
        assert actual_total_due > actual_provincial_tax, (
            f"[{row['case_id']}] Expected Toronto total (${actual_total_due}) to exceed "
            f"provincial tax (${actual_provincial_tax}) due to Municipal LTT."
        )
        assert expected_min_total - 5.0 <= actual_total_due <= expected_min_total + 150.0, (
            f"[{row['case_id']}] Expected Toronto closing total around ${expected_min_total}, "
            f"got ${actual_total_due}"
        )
    else:
        assert abs(actual_total_due - actual_provincial_tax) <= 5.0, (
            f"[{row['case_id']}] Expected no municipal surcharge (total ${actual_total_due} "
            f"vs provincial ${actual_provincial_tax})."
        )

    # Assertion 3: Total due on closing is consistent and meets expected minimum closing tax
    assert actual_total_due >= actual_provincial_tax and actual_total_due >= expected_min_total - 5.0, (
        f"[{row['case_id']}] Total due on closing (${actual_total_due}) failed consistency check."
    )


def test_land_transfer_tax_negative_empty_property_value(driver):
    """Flow 2 Negative Test: submitting an empty Property Value triggers validation error."""
    driver.get(LTT_URL)

    prop_input = wait_for_element(driver, PROPERTY_VALUE_INPUT)
    set_react_input(driver, prop_input, "")
    click_button_by_text(driver, "Calculate")

    error_locator = (
        By.XPATH,
        "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
        "'greater than $0')]",
    )
    error_el = WebDriverWait(driver, 15).until(
        lambda d: next((el for el in d.find_elements(*error_locator) if el.is_displayed()), False)
    )

    assert prop_input.get_attribute("aria-invalid") == "true", (
        "Expected Property value input to set aria-invalid='true'."
    )
    assert error_el.is_displayed(), "Expected empty property value error message to be visible."
    assert "greater than $0" in error_el.text.lower(), (
        f"Unexpected error message: '{error_el.text}'"
    )