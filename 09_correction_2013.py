"""
09_correction_2013.py

The figures the published article added in its correction of 20 November 2026.
Written on 28 December 2026, after the data was opened, so that a reader can
rebuild them from this repository. See THESIS_ADDENDUM.md, entry 6.

Scripts 03 to 06 are the first version of the piece and are left as they were:
they measure the grant tests from 2019, because the older grant's schedule had not
been found, and they build the fixed basket on 2013 weights with cells also split
by remaining lease. This script adds what the correction changed:

  Grants in 2013. The Additional CPF Housing Grant bands in force from 6 February
  2009, plus the CPF Housing Grant for resale flats of 30,000 dollars. The rows,
  with their sources, are in `grant_schedule_2013.csv`. Grants for 2019 and 2025
  are those of 04_grants.py.

  Method B as THESIS.md section 5 describes it: the median price in each cell of
  town and floor-area band, weighted by each cell's share of 2017 sales, with the
  weights held fixed. A Laspeyres index on price levels:

      index(t) = sum over cells of w2017(cell) x median(cell, t)

  scaled to 2013. THESIS.md fixes neither the edges of the floor-area bands nor the
  minimum number of sales in a cell. Both are the ones 03_basket.py already used:
  edges at 85, 95 and 105 square metres, five sales in every year. Eight other
  choices, tried after the result, are reported beside it and are not scored.

The loan, the repayment and the repayment share follow THESIS.md section 3, as
05_affordability.py does, on the hedonic path (A) and again on method B's path (B).

The script holds each figure as the article prints it and stops if the rounded
result differs. It scores nothing: the verdicts are on the site's scorecard and are
the author's rulings.

Two figures the article kept from the first version, both measured from 2019, are
listed apart as "rounded twice" and are not counted as matches. 05_affordability.py
stores the repayment share at two decimals and 06_tests.py rounds it again, which
gives the 37.8 and 0.6 the article prints. Rounded once they are 37.7 and 0.5.

Reads:  out/resale_clean.csv, out/index_hedonic.csv, out/index_hedonic_spline.csv
        out/index_basket.csv, out/grants_by_buyer.csv, out/affordability.csv
        grant_schedule_2013.csv, ltv_schedule.csv
        raw/income_percentiles_excl_cpf.csv
Writes: out/index_basket_sealed.csv      method B by year, with years of income
        out/basket_cell_choices.csv      the nine cell choices
        out/correction_by_buyer.csv      grants, loan and repayment share
        out/correction_figures.csv       every printed figure beside its value

Usage:  python 09_correction_2013.py     after 01 to 05
"""

import csv
import importlib.util
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

FIRST, LOW, LAST = 2013, 2019, 2025
WEIGHT_YEAR = 2017
YEARS = list(range(FIRST, LAST + 1))
BUYERS = ("p20", "p50", "p80")
EDGES = [0, 85, 95, 105, 1000]             # as 03_basket.py
MIN_CELL = 5                               # as 03_basket.py
OTHER_EDGES = [[0, 90, 100, 1000], [0, 80, 90, 100, 110, 1000]]
OTHER_MIN = [1, 5, 10]


def fail(msg):
    raise AssertionError("CORRECTION STOPPED: %s" % msg)


def load_step(name):
    """Import a numbered script, so its functions are used and not copied."""
    spec = importlib.util.spec_from_file_location("s" + name[:2],
                                                  os.path.join(HERE, name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- method B
def four_room():
    df = pd.read_csv(os.path.join(OUT, "resale_clean.csv"), low_memory=False,
                     usecols=["year", "town", "flat_type", "floor_area_sqm",
                              "resale_price"])
    df = df[df["flat_type"].str.upper().str.strip() == "4 ROOM"]
    df = df[df["year"].between(FIRST, LAST)].copy()
    df["town"] = df["town"].str.upper().str.strip()
    return df


def method_b(df, edges, min_cell):
    """Index by year (2013 = 100), cells kept, share of 2017 sales they cover."""
    band = pd.cut(df["floor_area_sqm"], edges, right=False).astype(str)
    cell = df["town"] + " | " + band
    grouped = df.groupby([cell, df["year"]])["resale_price"]
    count = grouped.size().unstack().reindex(columns=YEARS).fillna(0)
    median = grouped.median().unstack().reindex(columns=YEARS)
    keep = (count >= min_cell).all(axis=1)
    if not keep.any():
        fail("no cell has %d sales in every year" % min_cell)
    weight = count.loc[keep, WEIGHT_YEAR]
    covered = float(weight.sum() / count[WEIGHT_YEAR].sum())
    level = median.loc[keep].mul(weight / weight.sum(), axis=0).sum()
    return 100.0 * level / level[FIRST], int(keep.sum()), covered


# ------------------------------------------------------------------ grants
def grants_2013(income):
    """Total grant in 2013 at a monthly income, from grant_schedule_2013.csv."""
    mid = date(FIRST, 7, 1)                # the mid-year rule of 04_grants.py
    total = 0.0
    with open(os.path.join(HERE, "grant_schedule_2013.csv"), newline="",
              encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            start = date.fromisoformat(r["in_force_from"])
            end = date.fromisoformat(r["in_force_to"])
            if not start <= mid <= end:
                fail("a 2013 grant row is not in force on %s" % mid)
            if float(r["income_band_low"]) <= income <= float(r["income_band_high"]):
                total += float(r["amount"])
    return total


def main():
    grants_step = load_step("04_grants.py")
    afford = load_step("05_affordability.py")
    income = grants_step.load_income()
    table = pd.read_csv(os.path.join(OUT, "grants_by_buyer.csv"))
    later = table[table["grant_series_valid"]].set_index(
        ["year", "buyer"])["total_grant"]

    def grant(year, buyer):
        if year == FIRST:
            return grants_2013(income[buyer][year])
        return float(later[(year, buyer)])

    hed = pd.read_csv(os.path.join(OUT, "index_hedonic.csv")).set_index("year")
    spline = pd.read_csv(os.path.join(OUT, "index_hedonic_spline.csv")
                         ).set_index("year")
    anchor = float(hed.loc[FIRST, "raw_median"])

    df = four_room()
    index_b, n_cells, covered = method_b(df, EDGES, MIN_CELL)
    price = {"A": anchor * hed["index"] / 100.0, "B": anchor * index_b / 100.0}
    years_of_income = {p: pd.Series({y: price[p][y] / (12.0 * income["p50"][y])
                                     for y in YEARS}) for p in price}

    pd.DataFrame({
        "year": YEARS,
        "index_method_b": ["%.4f" % index_b[y] for y in YEARS],
        "index_hedonic": ["%.4f" % hed.loc[y, "index"] for y in YEARS],
        "price_method_b": ["%.0f" % price["B"][y] for y in YEARS],
        "years_of_income_b": ["%.4f" % years_of_income["B"][y] for y in YEARS],
        "years_of_income_a": ["%.4f" % years_of_income["A"][y] for y in YEARS],
    }).to_csv(os.path.join(OUT, "index_basket_sealed.csv"), index=False,
              lineterminator="\n")

    # ---- the nine cell choices
    rise_a = 100.0 * (price["A"][LAST] / price["A"][FIRST] - 1)
    choices = []
    for edges in [EDGES] + OTHER_EDGES:
        for min_cell in OTHER_MIN:
            ix, n, cov = method_b(df, edges, min_cell)
            rise = ix[LAST] - 100.0
            choices.append({
                "area_edges_sqm": " ".join(str(e) for e in edges[1:-1]),
                "min_sales_per_cell_year": min_cell,
                "used": edges == EDGES and min_cell == MIN_CELL,
                "cells": n, "share_of_2017_sales": "%.4f" % cov,
                "rise_pct": rise, "gap_to_hedonic_pts": rise_a - rise})
    gaps = [c["gap_to_hedonic_pts"] for c in choices]
    others = [c["gap_to_hedonic_pts"] for c in choices if not c["used"]]
    pd.DataFrame(choices).to_csv(os.path.join(OUT, "basket_cell_choices.csv"),
                                 index=False, lineterminator="\n",
                                 float_format="%.4f")

    # ---- grants, loan and repayment share
    def buyer_row(path, year, buyer, held=None):
        P = float(price[path][year])
        G = grant(year, buyer) if held is None else held
        mid = date(year, 7, 1)
        cap = afford.load_param("LTV_HDB_LOAN", mid) * P
        rate = afford.load_param("HDB_CONCESSIONARY_RATE", mid)
        loan = min(cap, max(P - G, 0.0))
        pay = afford.amortise(loan, rate, afford.TENURE_MONTHS)
        return {"path": path, "year": year, "buyer": buyer,
                "monthly_income": income[buyer][year], "price": P, "grant": G,
                "loan": loan, "set_by": "cap" if cap <= P - G else "grant",
                "repayment_share_pct": 100.0 * pay / income[buyer][year]}

    rows = {(p, y, b): buyer_row(p, y, b)
            for p in ("A", "B") for y in (FIRST, LOW, LAST) for b in BUYERS}
    pd.DataFrame(rows.values()).to_csv(
        os.path.join(OUT, "correction_by_buyer.csv"), index=False,
        lineterminator="\n", float_format="%.4f")

    def share(p, y, b):
        return rows[(p, y, b)]["repayment_share_pct"]

    def change(p, b, start=FIRST):
        return share(p, LAST, b) - share(p, start, b)

    def pct_change(p, b, start=FIRST):
        return 100.0 * (share(p, LAST, b) / share(p, start, b) - 1)

    def rise(p, start=FIRST):
        return float(price[p][LAST] - price[p][start])

    def covers(p, start=FIRST):
        return 100.0 * (grant(LAST, "p20") - grant(start, "p20")) / rise(p, start)

    raw_rise = float(hed.loc[LAST, "raw_index"]) - 100.0
    rise_b = float(index_b[LAST]) - 100.0
    first_basket = pd.read_csv(os.path.join(OUT, "index_basket.csv")
                               ).set_index("year")["index"]
    ya, yb = years_of_income["A"], years_of_income["B"]
    loan = {(p, y): rows[(p, y, "p20")]["loan"] for p in "AB" for y in (FIRST, LAST)}

    # ---- every figure, as the article prints it
    F = []

    def add(name, value, printed, places):
        F.append((name, float(value), printed, places))

    add("price rise 2013-2025, hedonic (A), per cent", rise_a, "40.4", 1)
    add("price rise 2013-2025, method B, per cent", rise_b, "35.6", 1)
    add("price rise 2013-2025, uncorrected median, per cent", raw_rise, "38.2", 1)
    add("price rise 2013-2025, hedonic with lease spline, per cent",
        float(spline.loc[LAST, "index"]) - 100.0, "40.6", 1)
    add("price rise 2013-2025, basket of the first version, per cent",
        100.0 * (first_basket[LAST] / first_basket[FIRST] - 1), "37.9", 1)
    add("transactions in the hedonic regression", hed["n"].sum(), "121765", 0)
    add("A less B, points", rise_a - rise_b, "4.8", 1)
    add("A less uncorrected median, points", rise_a - raw_rise, "2.2", 1)
    add("uncorrected median less B, points", raw_rise - rise_b, "2.6", 1)
    add("other cell choices tried", len(others), "8", 0)
    add("other cell choices with a gap over 5 points",
        sum(g > 5.0 for g in others), "7", 0)
    add("smallest gap over the nine choices, points", min(gaps), "4.5", 1)
    add("largest gap over the nine choices, points", max(gaps), "6.0", 1)
    add("median income rise 2013-2025, per cent",
        100.0 * (income["p50"][LAST] / income["p50"][FIRST] - 1), "51.3", 1)
    add("years of income 2013", ya[FIRST], "5.43", 2)
    add("years of income 2019, A", ya[LOW], "4.04", 2)
    add("years of income 2019, B", yb[LOW], "4.05", 2)
    add("years of income 2025, A", ya[LAST], "5.04", 2)
    add("years of income 2025, B", yb[LAST], "4.86", 2)
    add("fall in years of income from 2013, A", ya[FIRST] - ya[LAST], "0.39", 2)
    add("fall in years of income from 2013, B", yb[FIRST] - yb[LAST], "0.56", 2)
    add("rise in years of income from 2017, A", ya[LAST] - ya[2017], "0.76", 2)
    add("rise in years of income from 2017, B", yb[LAST] - yb[2017], "0.54", 2)
    add("year of the lowest years of income, A", ya.idxmin(), "2019", 0)
    add("year of the lowest years of income, B", yb.idxmin(), "2019", 0)
    add("p20 grants 2013, dollars", grant(FIRST, "p20"), "50000", 0)
    add("p20 grants 2019, dollars", grant(LOW, "p20"), "105000", 0)
    add("p20 grants 2025, dollars", grant(LAST, "p20"), "145000", 0)
    add("price rise 2013-2025, A, dollars", rise("A"), "184157", 0)
    add("grants cover of the price rise from 2013, A, per cent", covers("A"), "51.6", 1)
    add("grants cover of the price rise from 2013, B, per cent", covers("B"), "58.6", 1)
    add("grants cover of the price rise from 2019, A, per cent", covers("A", LOW), "17", 0)
    add("grants cover of the price rise from 2019, B, per cent", covers("B", LOW), "18.7", 1)
    add("p20 repayment share 2013, per cent", share("A", FIRST, "p20"), "60.4", 1)
    add("p80 repayment share 2013, per cent", share("A", FIRST, "p80"), "13.8", 1)
    add("p20 repayment share 2025, A, per cent", share("A", LAST, "p20"), "47.1", 1)
    add("p20 repayment share 2025, B, per cent", share("B", LAST, "p20"), "45.4", 1)
    add("p20 repayment share 2025 with the 2013 grant held, A, per cent",
        buyer_row("A", LAST, "p20", held=grant(FIRST, "p20"))["repayment_share_pct"],
        "47.1", 1)
    add("p50 fall from 2013, A, points", -change("A", "p50"), "6.0", 1)
    add("p50 fall from 2013, B, points", -change("B", "p50"), "6.7", 1)
    add("p80 fall from 2013, A, points", -change("A", "p80"), "3.0", 1)
    add("p80 fall from 2013, B, points", -change("B", "p80"), "3.4", 1)
    add("p50 rise from 2019, A, points", change("A", "p50", LOW), "1.8", 1)
    add("p20 change less p80 change from 2013, A, points smaller",
        change("A", "p80") - change("A", "p20"), "10.3", 1)
    add("p20 change less p80 change from 2013, B, points smaller",
        change("B", "p80") - change("B", "p20"), "11.5", 1)
    add("p20 change less p80 change from 2019, A, points larger",
        change("A", "p20", LOW) - change("A", "p80", LOW), "8.8", 1)
    for p, printed in (("A", ("22.0", "22.7", "22.0")), ("B", ("24.7", "25.3", "24.7"))):
        for b, txt in zip(BUYERS, printed):
            add("%s proportional fall from 2013, %s, per cent" % (b, p),
                -pct_change(p, b), txt, 1)
    for b, txt in zip(BUYERS, ("24.7", "9.7", "5.4")):
        add("%s proportional rise from 2019, A, per cent" % b,
            pct_change("A", b, LOW), txt, 1)
    add("p20 income rise 2013-2025, per cent",
        100.0 * (income["p20"][LAST] / income["p20"][FIRST] - 1), "51.7", 1)
    add("p20 loan rise 2013-2025, A, per cent",
        100.0 * (loan[("A", LAST)] / loan[("A", FIRST)] - 1), "18.3", 1)
    add("p20 loan rise 2013-2025, B, per cent",
        100.0 * (loan[("B", LAST)] / loan[("B", FIRST)] - 1), "14.2", 1)

    lines, bad = [], []
    for name, value, printed, places in F:
        got = "%.*f" % (places, value)
        ok = got == printed
        lines.append([name, "%.4f" % value, got, printed, "yes" if ok else "NO"])
        if not ok:
            bad.append("%s: %.6f gives %s, the article prints %s"
                       % (name, value, got, printed))

    # ---- kept from the first version, where the share is rounded twice
    stored = pd.read_csv(os.path.join(OUT, "affordability.csv")
                         ).set_index(["year", "buyer"])["msr_pct"]
    for name, value, twice, printed in (
            ("p20 repayment share 2019, A, per cent", share("A", LOW, "p20"),
             stored[(LOW, "p20")], "37.8"),
            ("p80 rise from 2019, A, points", change("A", "p80", LOW),
             stored[(LAST, "p80")] - stored[(LOW, "p80")], "0.6")):
        if "%.1f" % twice != printed:
            fail("%s: the first version's rounding gives %.1f, not %s"
                 % (name, twice, printed))
        lines.append([name, "%.4f" % value, "%.1f" % value, printed,
                      "rounded twice"])

    with open(os.path.join(OUT, "correction_figures.csv"), "w", newline="",
              encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["figure", "value", "rounded", "article_prints", "match"])
        w.writerows(lines)

    print("Method B as sealed: %d cells, %.1f per cent of 2017 sales"
          % (n_cells, 100.0 * covered))
    for name, value, got, printed, ok in lines:
        print("  %-66s %12s  prints %-7s %s" % (name, value, printed, ok))
    if bad:
        fail("%d figure(s) do not match the article:\n  %s"
             % (len(bad), "\n  ".join(bad)))
    print("all %d figures match the published article; 2 more, kept from the first "
          "version, match only when rounded twice" % len(F))


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
