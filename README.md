# Multi-Industry Data Generator (Power BI / SQL)

An interactive Python tool to generate **realistic synthetic datasets** across multiple industries for:

- Power BI Import mode
- SQL practice
- Data modeling & star schema learning
- Portfolio projects

## Supported industries

- SaaS
- Finance
- Healthcare
- Sport
- Construction
- Banking
- Manufacturing
- Renewable Energy
- Retail
- Transportation
- Education
- IT
- Real Estate
- Telecommunication
- Tourism
- Utilities

Each selected industry is exported into its **own folder**  
(e.g. `saas_data`, `finance_data`, `retail_data`).

---

## Features

- Interactive CLI (multi-select industries)
- Power BI Import–friendly sizes
- Separate folders per industry
- Deterministic randomness (seed-based)
- Automatic `dim_date` generation
- Star-schema–style tables
- CSV output (recommended for large data)

---

## Installation

```bash
pip install -r requirements.txt
Run
python multi_industry_generator.py
Follow the prompts to:

select industries

choose dataset size (Small / Medium / Large)

configure Import-mode options

Output structure
output/
├─ saas_data/
│  ├─ saas_dim_customer.csv
│  ├─ saas_fact_subscription.csv
│  ├─ dim_date.csv
│
├─ finance_data/
│  ├─ fin_fact_gl_transaction.csv
│  ├─ dim_date.csv
Recommended use
Load dim tables first, then facts

Create many-to-one relationships in Power BI

Use dim_date for all time intelligence

Start with Medium preset for Import mode