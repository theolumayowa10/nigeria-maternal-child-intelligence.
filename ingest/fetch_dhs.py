"""Refresh NDHS state indicators from the official DHS Program API.

Pulls the same indicators as data/raw/ndhs_2024_state.csv for the 2013, 2018 and 2023-24
rounds and writes data/raw/ndhs_state_api.csv (long format). Use it to:
  1. fill the five blank zero-dose values (Lagos, Ogun, Ondo, Osun, Oyo), and
  2. add earlier rounds if you want a survey-round trend.
Compare it with data/raw/ndhs_2024_state.csv, then copy any refreshed values across and rerun run_all.sh.

Usage:  python -I ingest/fetch_dhs.py            (needs internet access to api.dhsprogram.com)
Docs:   https://api.dhsprogram.com/  (indicator ids below are DHS standard ids)
"""
import csv, json, urllib.request
from pathlib import Path

INDICATORS = {
    "RH_ANCN_W_N4P": "anc4_pct",              # 4+ ANC visits
    "RH_DELA_C_SKP": "skilled_birth_pct",     # assistance by a skilled provider
    "RH_DELP_C_DHF": "facility_delivery_pct", # delivered in a health facility
    "CH_VACC_C_BAS": "basic_vacc_pct",        # all basic vaccinations
    "CH_VACC_C_NON": "zero_dose_pct",         # no vaccinations
    "CM_ECMR_C_U5M": "u5mr",                  # under-5 mortality (10-year rate for subnational)
}
URL = ("https://api.dhsprogram.com/rest/dhs/data?countryIds=NG&indicatorIds={ids}"
       "&surveyYear=2013,2018,2024&breakdown=subnational&perpage=5000&f=json")

def main() -> None:
    out = Path(__file__).resolve().parents[1] / "data/raw/ndhs_state_api.csv"
    with urllib.request.urlopen(URL.format(ids=",".join(INDICATORS)), timeout=120) as r:
        rows = json.load(r)["Data"]
    keep = [x for x in rows if x.get("CharacteristicCategory", "").lower().startswith("state")]
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["survey_year", "state", "indicator", "value", "ci_low", "ci_high", "denominator_unweighted"])
        for x in keep:
            state = x["CharacteristicLabel"].replace("FCT-Abuja", "FCT").replace("FCT Abuja", "FCT")
            w.writerow([x["SurveyYear"], state, INDICATORS[x["IndicatorId"]], x["Value"],
                        x.get("CILow", ""), x.get("CIHigh", ""), x.get("DenominatorUnweighted", "")])
    print(f"wrote {len(keep)} rows to {out}")

if __name__ == "__main__":
    main()
