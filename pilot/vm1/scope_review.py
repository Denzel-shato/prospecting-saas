"""Offline commercial screen for reviewed, documented monthly economics in USD."""
import argparse
import json
import os
from decimal import Decimal
from pathlib import Path

FIELDS = ("hours_avoidable", "hourly_cost_usd", "avoidable_errors",
          "cost_per_error_usd", "added_monthly_cost_usd")
GATES = ("current_problem", "buyer_confirmed", "custom_work_justified")


def worksheet(report):
    return [{"domain":row["domain"], "source_url":row["source"]["source_url"],
             "evidence":row["source"]["excerpt"], "review":row["commercial"],
             "basis":"", **dict.fromkeys(GATES + FIELDS)}
            for row in report["results"] if row["status"] == "research_only"]


def assess(row):
    result = {"domain":row["domain"], "budget":"unknown", "status":"incomplete"}
    if any(row.get(k) is False for k in GATES):
        return dict(result,status="hold")
    if (any(row.get(k) is not True for k in GATES) or not row.get("basis","").strip()
            or any(row.get(k) is None for k in FIELDS)):
        return result
    values = []
    for key in FIELDS:
        raw = row[key]
        if type(raw) not in (int,float,Decimal):
            raise ValueError(f"expected a number for {key}")
        value = Decimal(str(raw))
        if not value.is_finite() or not 0 <= value <= 10**9 or value.as_tuple().exponent < -2:
            raise ValueError(f"invalid amount for {key}")
        values.append(value)
    hours, rate, errors, cost, recurring = values
    monthly = hours*rate + errors*cost - recurring
    annual = 12*monthly
    result.update(status="scope_review" if annual >= 1500 else "below_floor",
                  monthly_net_usd=str(monthly), first_year_net_before_build_usd=str(annual),
                  project_hurdles_met_usd=[x for x in (1500,3000,5000,10000) if annual >= x])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--assess",action="store_true")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    os.umask(0o077)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    output = [assess(row) for row in data] if args.assess else worksheet(data)
    with args.out.open("x",encoding="utf-8") as out:
        json.dump(output,out,indent=2)


if __name__ == "__main__":
    main()
