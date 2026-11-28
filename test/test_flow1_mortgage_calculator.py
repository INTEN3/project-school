from pathlib import Path
import pandas as pd
import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from conftest import (
    click_button_by_text,
    get_body_lines,
    parse_currency,
    set_react_input,
)

MORTGAGE_URL = "https://wowa.ca/calculators/mortgage-calculator"
DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "mortgage_test_data.csv"


def load_mortgage_data():
    """Load test scenarios from the CSV dataset."""
    return pd.read_csv(DATA_FILE).to_dict(orient="records")


def get_mortgage_inputs(driver, timeout=15):
    """Explicitly wait for the 5 calculator inputs (Home Price, Rate, Down %, Down $, Years)."""
    def _find_inputs(d):
        visible = [
            el for el in d.find_elements(By.TAG_NAME, "input")
            if el.is_displayed() and el.get_attribute("type") in ("text", "number")
        ]
        # Skip the top Search bar (index 0)
        calc = [el for el in visible if el.get_attribute("placeholder") != "Search"][1:]
        if len(calc) >= 5 and calc[4].get_attribute("type") == "number":
            return calc
        return False

    return WebDriverWait(driver, timeout).until(_find_inputs)


def next_dollar_after(lines, start_idx):
    """Return the first standalone '$...' value appearing after start_idx."""
    for line in lines[start_idx + 1 : start_idx + 6]:
        if line.startswith("$"):
            return parse_currency(line)
    raise ValueError(f"No currency value found after '{lines[start_idx]}'")


@pytest.mark.parametrize("row", load_mortgage_data(), ids=lambda r: r["case_id"])
def test_mortgage_calculator_data_driven(driver, row):
    """Flow 1 Data-Driven Test: verifies monthly payment, CMHC rule, and total mortgage costs."""
    driver.get(MORTGAGE_URL)
    inputs = get_mortgage_inputs(driver)

    home_price = float(row["home_price"])
    down_payment = float(row["down_payment"])
    down_pct = int(round((down_payment / home_price) * 100))

    set_react_input(driver, inputs[0], int(home_price))             # Home Price
    set_react_input(driver, inputs[1], row["interest_rate"])        # Interest Rate %
    set_react_input(driver, inputs[2], down_pct)                    # Down Payment %
    set_react_input(driver, inputs[4], int(row["amortization_years"]))  # Amortization Years

    click_button_by_text(driver, "Calculate")

    # Explicit wait until the calculated breakdown renders on screen
    WebDriverWait(driver, 15).until(
        lambda d: "total mortgage costs" in d.find_element(By.TAG_NAME, "body").text.lower()
    )
    lines = get_body_lines(driver)
    lower_lines = [line.lower() for line in lines]

    # Parse Monthly Payment (including CMHC for high-ratio mortgages)
    if "including cmhc insurance" in lower_lines:
        inc_idx = lower_lines.index("including cmhc insurance")
        actual_monthly = next(
            parse_currency(line)
            for line in reversed(lines[max(0, inc_idx - 4) : inc_idx])
            if line.startswith("$")
        )
    else:
        mp_idx = lower_lines.index("monthly payment")
        actual_monthly = next_dollar_after(lines, mp_idx)

    # Parse CMHC Insurance Premium ($0 when absent on >=20% down mortgages)
    if "cmhc insurance premium" in lower_lines:
        cmhc_idx = lower_lines.index("cmhc insurance premium")
        actual_cmhc = next_dollar_after(lines, cmhc_idx)
    else:
        actual_cmhc = 0.0

    # Parse Total Mortgage Costs breakdown (Principal, Interest, Total)
    tmc_idx = lower_lines.index("total mortgage costs")
    tmc_slice = lines[tmc_idx : tmc_idx + 12]
    tmc_lower = [line.lower() for line in tmc_slice]

    actual_principal = next_dollar_after(tmc_slice, tmc_lower.index("principal"))
    actual_interest = next_dollar_after(tmc_slice, tmc_lower.index("interest"))
    actual_total_cost = next_dollar_after(tmc_slice, tmc_lower.index("total"))

    # Assertion 1: Monthly payment matches Canadian semi-annual compounding (+/- $5)
    assert abs(actual_monthly - float(row["expected_monthly_payment"])) <= 5.0, (
        f"[{row['case_id']}] Expected monthly payment ~${row['expected_monthly_payment']}, "
        f"got ${actual_monthly}"
    )

    # Assertion 2: CMHC insurance applies strictly when down payment is below 20%
    if down_pct < 20:
        assert actual_cmhc > 0 and abs(actual_cmhc - float(row["expected_cmhc"])) <= 5.0, (
            f"[{row['case_id']}] Expected CMHC ~${row['expected_cmhc']} for {down_pct}% down, "
            f"got ${actual_cmhc}"
        )
    else:
        assert actual_cmhc == 0.0, (
            f"[{row['case_id']}] Expected $0 CMHC for {down_pct}% down, got ${actual_cmhc}"
        )

    # Assertion 3: Base principal = Home Price - Down Payment, and Total = Principal + Interest
    expected_base_principal = home_price - down_payment
    assert abs(actual_principal - expected_base_principal) <= 5.0, (
        f"[{row['case_id']}] Expected principal ${expected_base_principal}, got ${actual_principal}"
    )
    assert abs((actual_principal + actual_interest) - actual_total_cost) <= 5.0, (
        f"[{row['case_id']}] Cost mismatch: {actual_principal} + {actual_interest} != {actual_total_cost}"
    )


def test_mortgage_calculator_negative_below_minimum_down_payment(driver):
    """Flow 1 Negative Test: entering a 2% down payment displays WOWA's minimum 5% error."""
    driver.get(MORTGAGE_URL)
    inputs = get_mortgage_inputs(driver)

    set_react_input(driver, inputs[0], 500000)  # Home Price
    set_react_input(driver, inputs[1], 5)       # Interest Rate %
    set_react_input(driver, inputs[2], 2)       # Invalid 2% Down Payment (minimum is 5%)
    set_react_input(driver, inputs[4], 25)      # Amortization Years

    click_button_by_text(driver, "Calculate")

    error_locator = (
        By.XPATH,
        "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
        "'cannot be less than 5%')]",
    )
    error_el = WebDriverWait(driver, 15).until(
        lambda d: next((el for el in d.find_elements(*error_locator) if el.is_displayed()), False)
    )

    assert error_el.is_displayed(), "Expected minimum down payment error to be visible."
    assert "cannot be less than 5%" in error_el.text.lower(), (
        f"Unexpected error message: '{error_el.text}'"
    )