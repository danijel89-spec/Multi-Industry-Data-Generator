import os
import sys
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker


# ----------------------------
# Helpers
# ----------------------------
def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def slug(name: str) -> str:
    return (
        name.lower()
        .replace("&", "and")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
        .replace(" ", "_")
        .replace("-", "_")
    )


def ask_choice(prompt: str, choices: list[str], default_idx: int = 0) -> str:
    for i, c in enumerate(choices, 1):
        print(f"  {i}. {c}")
    while True:
        raw = input(f"{prompt} [default {default_idx+1}]: ").strip()
        if raw == "":
            return choices[default_idx]
        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(choices):
                return choices[idx]
        print("Pick a valid option number.")


def ask_int(prompt: str, default: int, min_v: int = 0, max_v: int = 100_000_000) -> int:
    while True:
        raw = input(f"{prompt} [{default}]: ").strip()
        if raw == "":
            v = default
        else:
            try:
                v = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
        if v < min_v or v > max_v:
            print(f"Value must be between {min_v} and {max_v}.")
            continue
        return v


def ask_yes_no(prompt: str, default_yes: bool = True) -> bool:
    d = "Y/n" if default_yes else "y/N"
    while True:
        raw = input(f"{prompt} [{d}]: ").strip().lower()
        if raw == "":
            return default_yes
        if raw in ["y", "yes"]:
            return True
        if raw in ["n", "no"]:
            return False
        print("Type y or n.")


def pick_many(prompt: str, options: list[str]) -> list[str]:
    print("\nSelect one or more industries:")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print("Type: 1,3,5  OR  all")

    while True:
        raw = input(f"{prompt}: ").strip().lower()
        if raw in ["all", "a"]:
            return options
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print("Enter at least one number (e.g., 1,3) or 'all'.")
            continue
        if all(p.isdigit() for p in parts):
            idxs = sorted(set(int(p) - 1 for p in parts))
            if all(0 <= i < len(options) for i in idxs):
                return [options[i] for i in idxs]
        print("Invalid selection. Example: 2,4,7")


def gen_dim_date(out_dir: str, start: date, end: date) -> int:
    ds = pd.date_range(start=pd.Timestamp(start), end=pd.Timestamp(end), freq="D")
    df = pd.DataFrame({"date": ds.date})
    df["date_key"] = ds.strftime("%Y%m%d").astype(int)
    df["year"] = ds.year.astype(int)
    df["quarter"] = "Q" + ds.quarter.astype(str)
    df["month_no"] = ds.month.astype(int)
    df["month"] = ds.strftime("%B")
    df["month_short"] = ds.strftime("%b")
    df["month_year"] = ds.strftime("%Y-%m")
    df["week_no"] = ds.isocalendar().week.astype(int)
    df["day"] = ds.day.astype(int)
    df["day_name"] = ds.strftime("%A")
    df["is_weekend"] = (ds.weekday >= 5).astype(int)

    df.to_csv(os.path.join(out_dir, "dim_date.csv"), index=False)
    return len(df)


@dataclass
class Preset:
    dim_size: int
    fact_rows: int
    days: int


PRESETS = {
    "Small":  Preset(dim_size=5_000,  fact_rows=300_000,  days=365),
    "Medium": Preset(dim_size=25_000, fact_rows=2_000_000, days=3 * 365),
    "Large":  Preset(dim_size=60_000, fact_rows=5_000_000, days=5 * 365),
}


# ----------------------------
# Industry generators (CSV, Power BI Import friendly)
# Each returns (stats_dict, min_date, max_date)
# ----------------------------
def gen_saas(out_dir: str, seed: int, dim_size: int, months: int, include_usage: bool, usage_cap: int):
    rng = np.random.default_rng(seed)
    fake = Faker()
    Faker.seed(seed)
    random.seed(seed)

    ensure_dir(out_dir)

    plans = pd.DataFrame([
        {"plan_id": "BASIC", "plan_name": "Basic", "monthly_price": 29, "included_units": 1000},
        {"plan_id": "PRO",   "plan_name": "Pro", "monthly_price": 79, "included_units": 4000},
        {"plan_id": "BIZ",   "plan_name": "Business", "monthly_price": 179, "included_units": 12000},
        {"plan_id": "ENT",   "plan_name": "Enterprise", "monthly_price": 399, "included_units": 30000},
    ])

    countries = ["US", "DE", "FR", "GB", "NL", "ES", "IT", "SE", "PL", "RS"]
    segments = ["SMB", "Mid-Market", "Enterprise"]

    dim_customer = []
    for i in range(1, dim_size + 1):
        dim_customer.append({
            "customer_id": i,
            "customer_name": fake.company(),
            "country": rng.choice(countries),
            "segment": random.choices(segments, weights=[0.70, 0.22, 0.08], k=1)[0],
            "signup_date": fake.date_between(start_date="-4y", end_date="-30d"),
        })
    dim_customer = pd.DataFrame(dim_customer)

    end_month = date.today().replace(day=1)
    start_month = (pd.Timestamp(end_month) - pd.DateOffset(months=months - 1)).date().replace(day=1)
    month_starts = pd.date_range(start=pd.Timestamp(start_month), end=pd.Timestamp(end_month), freq="MS").date

    plan_ids = plans["plan_id"].tolist()
    plan_w = [0.45, 0.33, 0.17, 0.05]
    churn_base = {"SMB": 0.04, "Mid-Market": 0.025, "Enterprise": 0.012}

    subs, inv, usage = [], [], []

    for cust in dim_customer.itertuples(index=False):
        active = True
        current_plan = random.choices(plan_ids, weights=plan_w, k=1)[0]
        entry_idx = int(rng.integers(0, max(1, len(month_starts)//3)))

        for mi, m in enumerate(month_starts):
            if mi < entry_idx or not active:
                continue

            # plan changes
            if rng.random() < 0.06:
                if current_plan == "BASIC" and rng.random() < 0.6:
                    current_plan = "PRO"
                elif current_plan == "PRO" and rng.random() < 0.45:
                    current_plan = "BIZ"
                elif current_plan == "BIZ" and rng.random() < 0.25:
                    current_plan = "ENT"
                else:
                    current_plan = {"ENT":"BIZ","BIZ":"PRO","PRO":"BASIC","BASIC":"BASIC"}[current_plan]

            plan = plans.loc[plans["plan_id"] == current_plan].iloc[0]
            price = float(plan["monthly_price"])
            discount = 0.0
            if cust.segment == "Enterprise":
                discount = float(rng.choice([0,0.10,0.15,0.20], p=[0.45,0.25,0.20,0.10]))
            elif cust.segment == "Mid-Market" and rng.random() < 0.15:
                discount = 0.10

            mrr = price * (1 - discount)

            subs.append({"month": m, "customer_id": cust.customer_id, "plan_id": current_plan, "mrr": round(mrr,2)})
            inv.append({
                "invoice_id": f"INV-{cust.customer_id}-{m:%Y%m}",
                "invoice_month": m, "customer_id": cust.customer_id, "plan_id": current_plan,
                "amount": round(mrr,2),
                "status": random.choices(["Paid","Open","Overdue"], weights=[0.8,0.15,0.05], k=1)[0]
            })

            if include_usage and len(usage) < usage_cap:
                m_start = pd.Timestamp(m)
                m_end = (m_start + pd.offsets.MonthEnd(0)).date()
                days = pd.date_range(start=m_start.date(), end=m_end, freq="D").date
                intensity = {"BASIC":0.6,"PRO":1.0,"BIZ":1.5,"ENT":2.2}[current_plan]
                base_units = float(plan["included_units"]) / 30.0
                for d in days:
                    if len(usage) >= usage_cap:
                        break
                    if rng.random() < 0.45:
                        units = max(0, rng.normal(loc=base_units*intensity, scale=base_units*0.35))
                        usage.append({
                            "usage_date": d, "customer_id": cust.customer_id,
                            "metric": random.choices(["API Calls","Storage GB","Seats"], weights=[0.55,0.25,0.20], k=1)[0],
                            "units": round(float(units),2)
                        })

            churn_p = churn_base[cust.segment]
            if cust.segment == "Enterprise" and current_plan in ["BIZ","ENT"]:
                churn_p *= 0.6
            if rng.random() < churn_p:
                active = False

    saas_dim_customer = dim_customer
    saas_dim_plan = plans
    saas_fact_subscription = pd.DataFrame(subs)
    saas_fact_invoice = pd.DataFrame(inv)
    saas_fact_usage = pd.DataFrame(usage)

    saas_dim_customer.to_csv(os.path.join(out_dir, "saas_dim_customer.csv"), index=False)
    saas_dim_plan.to_csv(os.path.join(out_dir, "saas_dim_plan.csv"), index=False)
    saas_fact_subscription.to_csv(os.path.join(out_dir, "saas_fact_subscription.csv"), index=False)
    saas_fact_invoice.to_csv(os.path.join(out_dir, "saas_fact_invoice.csv"), index=False)
    if include_usage:
        saas_fact_usage.to_csv(os.path.join(out_dir, "saas_fact_usage.csv"), index=False)

    min_d = pd.to_datetime(saas_fact_subscription["month"]).min().date()
    max_d = pd.to_datetime(saas_fact_subscription["month"]).max().date()
    if include_usage and len(saas_fact_usage) > 0:
        min_d = min(min_d, pd.to_datetime(saas_fact_usage["usage_date"]).min().date())
        max_d = max(max_d, pd.to_datetime(saas_fact_usage["usage_date"]).max().date())

    stats = {
        "saas_dim_customer": len(saas_dim_customer),
        "saas_dim_plan": len(saas_dim_plan),
        "saas_fact_subscription": len(saas_fact_subscription),
        "saas_fact_invoice": len(saas_fact_invoice),
        "saas_fact_usage": len(saas_fact_usage) if include_usage else 0
    }
    return stats, min_d, max_d


def gen_finance(out_dir: str, seed: int, fact_rows: int, include_text: bool):
    rng = np.random.default_rng(seed)
    fake = Faker()
    Faker.seed(seed)
    random.seed(seed)

    ensure_dir(out_dir)

    dim_account = pd.DataFrame([
        {"account_no":"4000","account_name":"Revenue - Product","account_group":"Revenue"},
        {"account_no":"4010","account_name":"Revenue - Services","account_group":"Revenue"},
        {"account_no":"4020","account_name":"Revenue - Subscription","account_group":"Revenue"},
        {"account_no":"5000","account_name":"COGS - Materials","account_group":"COGS"},
        {"account_no":"5010","account_name":"COGS - Hosting","account_group":"COGS"},
        {"account_no":"6000","account_name":"OPEX - Salaries","account_group":"OPEX"},
        {"account_no":"6010","account_name":"OPEX - Marketing","account_group":"OPEX"},
        {"account_no":"6020","account_name":"OPEX - Rent","account_group":"OPEX"},
        {"account_no":"6030","account_name":"OPEX - Travel","account_group":"OPEX"},
        {"account_no":"6040","account_name":"OPEX - Software","account_group":"OPEX"},
        {"account_no":"7000","account_name":"Other Income/Expense","account_group":"Other"},
    ])

    dim_cc = pd.DataFrame([{
        "cost_center_id": i,
        "cost_center": random.choices(["Sales","Marketing","R&D","G&A","Support"], weights=[0.23,0.18,0.28,0.19,0.12], k=1)[0],
        "region": random.choices(["NA","EMEA","APAC","LATAM"], weights=[0.40,0.33,0.17,0.10], k=1)[0]
    } for i in range(1, 51)])

    start = date.today() - timedelta(days=1095)
    end = date.today()

    vendor_pool = [fake.company() for _ in range(400)] if include_text else None
    desc_pool = [f"{fake.word().title()} {fake.word().title()} {fake.word().title()}" for _ in range(600)] if include_text else None

    rows = []
    for i in range(1, fact_rows + 1):
        d = start + timedelta(days=int(rng.integers(0, (end-start).days + 1)))
        acc = dim_account.iloc[int(rng.integers(0, len(dim_account)))]
        cc = dim_cc.iloc[int(rng.integers(0, len(dim_cc)))]

        grp = acc["account_group"]
        if grp == "Revenue":
            amt = abs(rng.normal(1200, 900))
        elif grp == "COGS":
            amt = -abs(rng.normal(500, 420))
        elif grp == "OPEX":
            amt = -abs(rng.normal(350, 500))
        else:
            amt = rng.normal(0, 300)

        r = {
            "gl_id": i,
            "posting_date": d,
            "account_no": acc["account_no"],
            "cost_center_id": int(cc["cost_center_id"]),
            "amount": round(float(amt),2),
            "currency": random.choices(["USD","EUR","GBP"], weights=[0.55,0.35,0.10], k=1)[0],
        }
        if include_text:
            r["vendor_customer"] = vendor_pool[int(rng.integers(0, len(vendor_pool)))]
            r["description"] = desc_pool[int(rng.integers(0, len(desc_pool)))]
        rows.append(r)

    fact = pd.DataFrame(rows)

    dim_account.to_csv(os.path.join(out_dir, "fin_dim_account.csv"), index=False)
    dim_cc.to_csv(os.path.join(out_dir, "fin_dim_cost_center.csv"), index=False)
    fact.to_csv(os.path.join(out_dir, "fin_fact_gl_transaction.csv"), index=False)

    stats = {
        "fin_dim_account": len(dim_account),
        "fin_dim_cost_center": len(dim_cc),
        "fin_fact_gl_transaction": len(fact),
    }
    return stats, pd.to_datetime(fact["posting_date"]).min().date(), pd.to_datetime(fact["posting_date"]).max().date()


# ---- Generic “industry template” generator (fast to add many industries) ----
def gen_template_industry(
    out_dir: str,
    seed: int,
    industry_key: str,
    dim_size: int,
    fact_rows: int,
    days: int,
    schema: dict
):
    """
    schema example:
      {
        "dims": {
          "dim_customer": {"id":"customer_id", "fields":[("country", ...), ...]},
          ...
        },
        "fact": {
          "name": "fact_x",
          "date_col": "date",
          "measures": {...}
        }
      }
    """
    rng = np.random.default_rng(seed)
    fake = Faker()
    Faker.seed(seed)
    random.seed(seed)

    ensure_dir(out_dir)

    start = date.today() - timedelta(days=days - 1)
    end = date.today()

    # Build dims
    dims = {}
    for dim_name, dim_def in schema["dims"].items():
        id_col = dim_def["id"]
        rows = []
        for i in range(1, dim_def.get("rows", dim_size) + 1):
            row = {id_col: i}
            for field_fn in dim_def["fields"]:
                row.update(field_fn(i, rng, fake))
            rows.append(row)
        df = pd.DataFrame(rows)
        dims[dim_name] = df
        df.to_csv(os.path.join(out_dir, f"{industry_key}_{dim_name}.csv"), index=False)

    # Build fact
    fact_def = schema["fact"]
    fact_name = fact_def["name"]
    date_col = fact_def["date_col"]
    rows = []
    dim_refs = fact_def["dim_refs"]

    for i in range(1, fact_rows + 1):
        d = start + timedelta(days=int(rng.integers(0, days)))
        row = {fact_def.get("id", "id"): i, date_col: d}
        for ref in dim_refs:
            # ref: ("dim_customer", "customer_id", "customer_id")
            dim_name, dim_id_col, fact_fk = ref
            max_id = dims[dim_name][dim_id_col].max()
            row[fact_fk] = int(rng.integers(1, max_id + 1))

        # measures
        for m_fn in fact_def["measures"]:
            row.update(m_fn(i, rng, fake))

        rows.append(row)

    fact = pd.DataFrame(rows)
    fact.to_csv(os.path.join(out_dir, f"{industry_key}_{fact_name}.csv"), index=False)

    stats = {f"{industry_key}_{k}": len(v) for k, v in dims.items()}
    stats[f"{industry_key}_{fact_name}"] = len(fact)
    return stats, start, end


# ----------------------------
# Industry schemas (simple & realistic enough for Power BI practice)
# ----------------------------
def schemas():
    countries = ["US","DE","FR","GB","NL","ES","IT","SE","PL","RS"]

    def f_country(_i, rng, _fake):
        return {"country": rng.choice(countries)}

    def f_name_company(_i, _rng, fake):
        return {"name": fake.company()}

    def f_name_person(_i, _rng, fake):
        return {"name": fake.name()}

    def f_city(_i, _rng, fake):
        return {"city": fake.city()}

    def f_segment(_i, _rng, _fake):
        return {"segment": random.choices(["SMB","Mid","Enterprise"], weights=[0.7,0.22,0.08], k=1)[0]}

    def m_amount(mean, sd, sign=1):
        def _fn(_i, rng, _fake):
            return {"amount": round(float(sign * abs(rng.normal(mean, sd))), 2)}
        return _fn

    def m_qty():
        def _fn(_i, rng, _fake):
            return {"quantity": int(max(1, rng.poisson(2)))}
        return _fn

    def m_score(minv=0, maxv=100):
        def _fn(_i, rng, _fake):
            return {"score": int(rng.integers(minv, maxv+1))}
        return _fn

    def m_kwh():
        def _fn(_i, rng, _fake):
            return {"kwh": round(float(max(0, rng.normal(38, 18))), 2)}
        return _fn

    def m_minutes():
        def _fn(_i, rng, _fake):
            return {"minutes": int(max(0, rng.poisson(6)))}
        return _fn

    def m_distance():
        def _fn(_i, rng, _fake):
            return {"km": round(float(max(0, rng.normal(18, 12))), 2)}
        return _fn

    SCHEMAS = {
        "healthcare": {
            "dims": {
                "dim_patient": {"id":"patient_id", "fields":[f_name_person, f_country]},
                "dim_provider": {"id":"provider_id", "fields":[f_name_person, f_city]},
                "dim_facility": {"id":"facility_id", "fields":[f_name_company, f_city]},
            },
            "fact": {
                "name":"fact_claim",
                "id":"claim_id",
                "date_col":"service_date",
                "dim_refs":[("dim_patient","patient_id","patient_id"), ("dim_provider","provider_id","provider_id"), ("dim_facility","facility_id","facility_id")],
                "measures":[m_amount(220, 180, sign=1)]
            }
        },
        "sport": {
            "dims": {
                "dim_team": {"id":"team_id", "fields":[f_name_company, f_country]},
                "dim_venue": {"id":"venue_id", "fields":[f_name_company, f_city]},
            },
            "fact": {
                "name":"fact_match",
                "id":"match_id",
                "date_col":"match_date",
                "dim_refs":[("dim_team","team_id","home_team_id"), ("dim_team","team_id","away_team_id"), ("dim_venue","venue_id","venue_id")],
                "measures":[m_score(0,6)]
            }
        },
        "construction": {
            "dims": {
                "dim_project": {"id":"project_id", "fields":[f_name_company, f_city]},
                "dim_vendor": {"id":"vendor_id", "fields":[f_name_company, f_country]},
            },
            "fact": {
                "name":"fact_cost",
                "id":"cost_id",
                "date_col":"posting_date",
                "dim_refs":[("dim_project","project_id","project_id"), ("dim_vendor","vendor_id","vendor_id")],
                "measures":[m_amount(900, 1200, sign=-1)]
            }
        },
        "banking": {
            "dims": {
                "dim_customer": {"id":"customer_id", "fields":[f_name_person, f_country, f_segment]},
                "dim_branch": {"id":"branch_id", "fields":[f_city, f_country]},
                "dim_account": {"id":"account_id", "fields":[lambda _i,_rng,_fake: {"account_type": random.choices(["Checking","Savings","Credit"], [0.55,0.30,0.15], k=1)[0]}]},
            },
            "fact": {
                "name":"fact_transaction",
                "id":"txn_id",
                "date_col":"txn_date",
                "dim_refs":[("dim_customer","customer_id","customer_id"), ("dim_branch","branch_id","branch_id"), ("dim_account","account_id","account_id")],
                "measures":[lambda _i,rng,_fake: {"amount": round(float(rng.normal(0, 180)),2)}]
            }
        },
        "manufacture": {
            "dims": {
                "dim_product": {"id":"product_id", "fields":[lambda _i,_rng,fake: {"product": f"{fake.word().title()} {fake.word().title()}"}, lambda _i,_rng,_fake: {"category": random.choices(["A","B","C"], [0.5,0.35,0.15], k=1)[0]}]},
                "dim_plant": {"id":"plant_id", "fields":[f_city, f_country]},
                "dim_supplier": {"id":"supplier_id", "fields":[f_name_company, f_country]},
            },
            "fact": {
                "name":"fact_production",
                "id":"prod_id",
                "date_col":"production_date",
                "dim_refs":[("dim_product","product_id","product_id"), ("dim_plant","plant_id","plant_id"), ("dim_supplier","supplier_id","supplier_id")],
                "measures":[m_qty(), m_amount(55, 45, sign=1)]
            }
        },
        "renewable_energy": {
            "dims": {
                "dim_site": {"id":"site_id", "fields":[f_city, f_country, lambda _i,_rng,_fake: {"site_type": random.choices(["Solar","Wind","Hydro"], [0.5,0.4,0.1], k=1)[0]}]},
                "dim_asset": {"id":"asset_id", "fields":[lambda _i,_rng,fake: {"asset_name": f"{fake.word().title()}-{random.randint(100,999)}"}]},
            },
            "fact": {
                "name":"fact_generation_daily",
                "id":"gen_id",
                "date_col":"date",
                "dim_refs":[("dim_site","site_id","site_id"), ("dim_asset","asset_id","asset_id")],
                "measures":[lambda _i,rng,_fake: {"mwh": round(float(max(0, rng.normal(6.5, 3.2))),2)}]
            }
        },
        "retail": {
            "dims": {
                "dim_store": {"id":"store_id", "fields":[f_city, f_country]},
                "dim_product": {"id":"product_id", "fields":[lambda _i,_rng,fake: {"product": f"{fake.word().title()} {fake.word().title()}"}, lambda _i,_rng,_fake: {"category": random.choices(["Electronics","Home","Sports","Beauty","Books","Fashion"], [0.22,0.18,0.16,0.14,0.12,0.18], k=1)[0]}]},
                "dim_customer": {"id":"customer_id", "fields":[f_name_person, f_country]},
            },
            "fact": {
                "name":"fact_sales_line",
                "id":"sales_line_id",
                "date_col":"sales_date",
                "dim_refs":[("dim_store","store_id","store_id"), ("dim_product","product_id","product_id"), ("dim_customer","customer_id","customer_id")],
                "measures":[m_qty(), lambda _i,rng,_fake: {"net_sales": round(float(max(0, rng.normal(42, 38))),2)}]
            }
        },
        "transportation": {
            "dims": {
                "dim_route": {"id":"route_id", "fields":[lambda _i,_rng,_fake: {"route": f"R-{random.randint(1,999):03d}"}, f_city]},
                "dim_vehicle": {"id":"vehicle_id", "fields":[lambda _i,_rng,_fake: {"vehicle_type": random.choices(["Bus","Truck","Train","Van"], [0.35,0.30,0.20,0.15], k=1)[0]}]},
            },
            "fact": {
                "name":"fact_trip",
                "id":"trip_id",
                "date_col":"trip_date",
                "dim_refs":[("dim_route","route_id","route_id"), ("dim_vehicle","vehicle_id","vehicle_id")],
                "measures":[m_distance()]
            }
        },
        "education": {
            "dims": {
                "dim_student": {"id":"student_id", "fields":[f_name_person, f_country]},
                "dim_course": {"id":"course_id", "fields":[lambda _i,_rng,fake: {"course": f"{fake.word().title()} {fake.word().title()}"}, lambda _i,_rng,_fake: {"level": random.choices(["Intro","Intermediate","Advanced"], [0.45,0.40,0.15], k=1)[0]}]},
                "dim_school": {"id":"school_id", "fields":[f_name_company, f_city]},
            },
            "fact": {
                "name":"fact_enrollment",
                "id":"enroll_id",
                "date_col":"enroll_date",
                "dim_refs":[("dim_student","student_id","student_id"), ("dim_course","course_id","course_id"), ("dim_school","school_id","school_id")],
                "measures":[m_score(50, 100)]
            }
        },
        "it": {
            "dims": {
                "dim_user": {"id":"user_id", "fields":[f_name_person, lambda _i,_rng,_fake: {"department": random.choices(["Sales","IT","Ops","Finance","HR"], [0.22,0.25,0.20,0.18,0.15], k=1)[0]}]},
                "dim_system": {"id":"system_id", "fields":[lambda _i,_rng,fake: {"system": f"{fake.word().title()}-{fake.word().title()}"}, lambda _i,_rng,_fake: {"criticality": random.choices(["Low","Medium","High"], [0.35,0.45,0.20], k=1)[0]}]},
            },
            "fact": {
                "name":"fact_ticket",
                "id":"ticket_id",
                "date_col":"created_date",
                "dim_refs":[("dim_user","user_id","requester_user_id"), ("dim_system","system_id","system_id")],
                "measures":[lambda _i,rng,_fake: {"resolution_hours": round(float(max(0.2, rng.normal(12, 18))),2)}]
            }
        },
        "real_estate": {
            "dims": {
                "dim_property": {"id":"property_id", "fields":[f_city, f_country, lambda _i,_rng,_fake: {"property_type": random.choices(["Apartment","House","Office","Land"], [0.45,0.35,0.15,0.05], k=1)[0]}]},
                "dim_agent": {"id":"agent_id", "fields":[f_name_person, f_city]},
                "dim_client": {"id":"client_id", "fields":[f_name_person, f_country]},
            },
            "fact": {
                "name":"fact_deal",
                "id":"deal_id",
                "date_col":"deal_date",
                "dim_refs":[("dim_property","property_id","property_id"), ("dim_agent","agent_id","agent_id"), ("dim_client","client_id","client_id")],
                "measures":[lambda _i,rng,_fake: {"deal_value": round(float(max(20_000, rng.normal(120_000, 90_000))),2)}]
            }
        },
        "telecommunication": {
            "dims": {
                "dim_subscriber": {"id":"subscriber_id", "fields":[f_country, f_segment]},
                "dim_plan": {"id":"plan_id", "fields":[lambda _i,_rng,_fake: {"plan": random.choices(["Prepaid","Postpaid","Business"], [0.45,0.40,0.15], k=1)[0]}]},
            },
            "fact": {
                "name":"fact_cdr",
                "id":"cdr_id",
                "date_col":"call_date",
                "dim_refs":[("dim_subscriber","subscriber_id","subscriber_id"), ("dim_plan","plan_id","plan_id")],
                "measures":[m_minutes(), lambda _i,rng,_fake: {"mb_data": round(float(max(0, rng.normal(220, 380))),2)}]
            }
        },
        "tourism": {
            "dims": {
                "dim_hotel": {"id":"hotel_id", "fields":[f_name_company, f_city, f_country]},
                "dim_guest": {"id":"guest_id", "fields":[f_name_person, f_country]},
            },
            "fact": {
                "name":"fact_booking",
                "id":"booking_id",
                "date_col":"booking_date",
                "dim_refs":[("dim_hotel","hotel_id","hotel_id"), ("dim_guest","guest_id","guest_id")],
                "measures":[lambda _i,rng,_fake: {"nights": int(max(1, rng.poisson(3)))}, lambda _i,rng,_fake: {"revenue": round(float(max(40, rng.normal(220, 160))),2)}]
            }
        },
        "utilities": {
            "dims": {
                "dim_customer": {"id":"customer_id", "fields":[f_country, f_city, f_segment]},
                "dim_meter": {"id":"meter_id", "fields":[lambda _i,_rng,_fake: {"meter_type": random.choices(["Electricity","Gas","Water"], [0.6,0.25,0.15], k=1)[0]}]},
            },
            "fact": {
                "name":"fact_consumption_daily",
                "id":"cons_id",
                "date_col":"date",
                "dim_refs":[("dim_customer","customer_id","customer_id"), ("dim_meter","meter_id","meter_id")],
                "measures":[m_kwh()]
            }
        },
        "healthcare": None,  # already defined above
    }

    # Note: healthcare already included in dict earlier; keep this for clarity.
    return SCHEMAS


# ----------------------------
# Main
# ----------------------------
def main():
    print("\n=== Multi-Industry Random Data Generator (Power BI Import) ===\n")

    all_industries = [
        "SaaS",
        "Finance",
        "Healthcare",
        "Sport",
        "Construction",
        "Banking",
        "Manufacture",
        "Renewable Energy",
        "Retail",
        "Transportation",
        "Education",
        "IT",
        "Real Estate",
        "Telecommunication",
        "Tourism",
        "Utilities",
    ]

    selected = pick_many("Your selection", all_industries)
    preset = ask_choice("Pick size preset", ["Small", "Medium", "Large"], default_idx=1)

    out_root = input("Output root folder [./output]: ").strip() or "./output"
    seed = ask_int("Random seed", default=42, min_v=0, max_v=999_999_999)

    ensure_dir(out_root)

    # Import-mode toggles
    include_saas_usage = False
    include_fin_text = False
    if "SaaS" in selected:
        include_saas_usage = ask_yes_no("Include SaaS daily usage table? (can be big)", default_yes=True)
    if "Finance" in selected:
        include_fin_text = ask_yes_no("Include Finance text fields (vendor/description)? (slower Import)", default_yes=False)

    p = PRESETS[preset]
    sc = schemas()

    print("\nGenerating...\n")

    for idx, industry in enumerate(selected):
        industry_key = slug(industry)
        industry_folder = os.path.join(out_root, f"{industry_key}_data")
        ensure_dir(industry_folder)

        stats = {}
        min_d = date.today()
        max_d = date.today()

        # Dedicated implementations
        if industry == "SaaS":
            months = 48 if preset == "Medium" else 36 if preset == "Small" else 60
            usage_cap = 500_000 if preset == "Small" else 1_500_000 if preset == "Medium" else 3_000_000
            stats, min_d, max_d = gen_saas(
                out_dir=industry_folder,
                seed=seed + idx * 1000,
                dim_size=p.dim_size,
                months=months,
                include_usage=include_saas_usage,
                usage_cap=usage_cap,
            )

        elif industry == "Finance":
            stats, min_d, max_d = gen_finance(
                out_dir=industry_folder,
                seed=seed + idx * 1000,
                fact_rows=p.fact_rows,
                include_text=include_fin_text,
            )

        else:
            # Template-based industries
            key_map = {
                "Healthcare": "healthcare",
                "Sport": "sport",
                "Construction": "construction",
                "Banking": "banking",
                "Manufacture": "manufacture",
                "Renewable Energy": "renewable_energy",
                "Retail": "retail",
                "Transportation": "transportation",
                "Education": "education",
                "IT": "it",
                "Real Estate": "real_estate",
                "Telecommunication": "telecommunication",
                "Tourism": "tourism",
                "Utilities": "utilities",
            }
            k = key_map[industry]

            # Slightly tune some industries for realism
            # (e.g., daily-based facts for energy/utilities/telecom)
            fact_rows = p.fact_rows
            days = p.days

            if k in ["renewable_energy", "utilities"]:
                # daily grains: smaller fact count but multi-year
                fact_rows = min(p.fact_rows, 1_200_000 if preset != "Small" else 300_000)
                days = p.days

            if k == "telecommunication":
                # call detail records can be huge; keep controlled for Import mode
                fact_rows = min(p.fact_rows, 2_500_000 if preset == "Large" else p.fact_rows)

            stats, min_d, max_d = gen_template_industry(
                out_dir=industry_folder,
                seed=seed + idx * 1000,
                industry_key=k,
                dim_size=p.dim_size,
                fact_rows=fact_rows,
                days=days,
                schema=sc[k],
            )

        # DimDate per industry folder
        dd_rows = gen_dim_date(industry_folder, min_d, max_d)
        stats["dim_date"] = dd_rows

        # print stats
        print(f"✅ {industry} -> {os.path.abspath(industry_folder)}")
        for k, v in stats.items():
            print(f"   - {k}: {v:,} rows")
        print()

    print("Done.\nPower BI tip: load dim_date + dim_* first, then fact_* and create many-to-one relationships.\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(0)
