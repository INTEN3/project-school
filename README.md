# WOWA.ca Selenium Automation Suite

Automated end-to-end tests for two user flows on [WOWA.ca](https://wowa.ca/) using Python, Selenium WebDriver, pytest, and pandas.

## Covered User Flows
1. **Mortgage Payment Calculator** (`test/test_flow1_mortgage_calculator.py`)
   - Data-driven CSV suite (`data/mortgage_test_data.csv`, 4 scenarios) verifying monthly payment accuracy, CMHC default insurance threshold rules, and total mortgage principal/cost consistency.
   - Negative test verifying the `"Downpayment cannot be less than 5%"` validation error.
2. **Land Transfer Tax Calculator** (`test/test_flow2_land_transfer_tax.py`)
   - Data-driven CSV suite (`data/land_transfer_tax_data.csv`, 4 scenarios) verifying provincial tax brackets (Ontario and British Columbia), Toronto Municipal Land Transfer Tax (MLTT) surcharges, and total closing tax consistency.
   - Negative test verifying `aria-invalid="true"` and the `"Enter a property value greater than $0"` validation error on an empty Property Value field.

## How to Run
```bash
pip install -r requirements.txt
python -m pytest -v
