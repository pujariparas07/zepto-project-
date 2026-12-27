"""Clean Zippto Night Owl raw orders dataset and export cleaned CSVs.

Reads:
    DATA/RAW/orders.csv
    DATA/RAW/stores.csv, riders.csv, customers.csv (for referential checks)

Writes:
    DATA/CLEAN/Cleaned_orders.csv           (335,647 non-test unique rows: DELIVERED, REFUNDED, CANCELLED)
    DATA/CLEAN/Cleaned_orders_delivered.csv (316,981 non-test unique DELIVERED orders)
    DATA/CLEAN/Cleaned_refunds.csv          (10,005 non-test unique REFUNDED rows linked to parent orders)
"""

import csv
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta

BASE_DIR = r"C:\Users\Kashish Rathod\OneDrive\Desktop\ZIPTTO_PROJECT"
RAW_DIR = os.path.join(BASE_DIR, "DATA", "RAW")
CLEAN_DIR = os.path.join(BASE_DIR, "DATA", "CLEAN")

LAUNCH_IST = datetime(2026, 9, 28, 0, 0, 0)
IST_OFFSET = timedelta(hours=5, minutes=30)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

ORIGINAL_COLS = [
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "created_at",
    "source_system",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
]

HELPER_COLS = [
    "base_order_id",
    "order_date_ist",
    "order_hour_ist",
    "is_night",
    "since_launch",
    "is_on_time",
]

REFUND_EXTRA_COLS = ["parent_created_at_ist"]


def load_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_to_ist(ts_str):
    ts_str = ts_str.strip()
    if ts_str.endswith("Z"):
        dt_utc = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%SZ")
        return dt_utc + IST_OFFSET, True
    dt_ist = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
    return dt_ist, False


def main():
    os.makedirs(CLEAN_DIR, exist_ok=True)

    # Load dimension tables for validation
    stores = {r["store_id"]: r for r in load_csv(os.path.join(RAW_DIR, "stores.csv"))}
    riders = {r["rider_id"]: r for r in load_csv(os.path.join(RAW_DIR, "riders.csv"))}
    customers = {r["customer_id"]: r for r in load_csv(os.path.join(RAW_DIR, "customers.csv"))}

    raw_rows = load_csv(os.path.join(RAW_DIR, "orders.csv"))
    total_raw = len(raw_rows)

    # Step 1: Normalize timestamps (UTC -> IST) & city names before deduplication
    raw_utc_count = 0
    raw_city_fixed = 0
    normalized_by_oid = defaultdict(list)

    for r in raw_rows:
        nr = {c: (r[c].strip() if r[c] is not None else "") for c in ORIGINAL_COLS}

        # Standardize city
        raw_city = r["city"]
        city_key = nr["city"].lower()
        if city_key not in CITY_MAP:
            raise ValueError(f"Unmapped city value: {raw_city!r} on order {nr['order_id']}")
        canonical_city = CITY_MAP[city_key]
        if raw_city != canonical_city:
            raw_city_fixed += 1
        nr["city"] = canonical_city

        # Convert timestamp to IST
        dt_ist, was_utc = parse_to_ist(nr["created_at"])
        if was_utc:
            raw_utc_count += 1
        nr["created_at"] = dt_ist.strftime("%Y-%m-%d %H:%M:%S")
        nr["_dt_ist"] = dt_ist

        normalized_by_oid[nr["order_id"]].append(nr)

    # Step 2: Deduplicate by order_id (verify zero business-field conflicts)
    dedup_rows = []
    dup_removed_total = 0
    dup_removed_by_status = Counter()
    dup_removed_by_test = Counter()

    compare_cols = [c for c in ORIGINAL_COLS if c != "source_system"]

    for oid, rlist in normalized_by_oid.items():
        if len(rlist) > 1:
            # Verify all non-source_system fields are identical after normalization
            first_sig = tuple(rlist[0][c] for c in compare_cols)
            for other in rlist[1:]:
                other_sig = tuple(other[c] for c in compare_cols)
                if other_sig != first_sig:
                    raise ValueError(f"Conflicting duplicate rows for {oid}: {rlist}")

            extra = len(rlist) - 1
            dup_removed_total += extra
            dup_removed_by_status[rlist[0]["status"]] += extra
            dup_removed_by_test[rlist[0]["is_test"]] += extra

            # Deterministically prefer 'app' when both app and legacy_pos exist
            chosen = next((x for x in rlist if x["source_system"] == "app"), rlist[0])
            dedup_rows.append(chosen)
        else:
            dedup_rows.append(rlist[0])

    # Step 3: Remove test orders
    clean_rows = []
    test_unique_removed = 0
    for r in dedup_rows:
        is_test_flag = r["is_test"].lower() == "true"
        is_test_id = r["order_id"].startswith("T") or r["customer_id"] == "C_TEST_QA"
        if is_test_flag != is_test_id:
            raise ValueError(f"Inconsistent test flag on order {r['order_id']}: {r}")
        if is_test_flag:
            test_unique_removed += 1
            continue
        clean_rows.append(r)

    # Step 4: Index delivered orders for refund parent linking & validate integrity
    delivered_by_oid = {}
    for r in clean_rows:
        # Referential integrity checks
        if r["customer_id"] not in customers:
            raise ValueError(f"Orphan customer_id: {r['customer_id']}")
        if r["store_id"] not in stores:
            raise ValueError(f"Orphan store_id: {r['store_id']}")
        if r["rider_id"] not in riders:
            raise ValueError(f"Orphan rider_id: {r['rider_id']}")
        if r["city"] != stores[r["store_id"]]["city"]:
            raise ValueError(f"City mismatch vs store on {r['order_id']}")
        if r["city"] != riders[r["rider_id"]]["city"]:
            raise ValueError(f"City mismatch vs rider on {r['order_id']}")

        if r["status"] == "DELIVERED":
            gmv = float(r["gmv"])
            disc = float(r["discount"])
            fee = float(r["delivery_fee"])
            prom = float(r["promised_minutes"])
            deliv = float(r["delivered_minutes"])
            assert gmv > 0 and 0 <= disc <= gmv and fee >= 0 and prom > 0 and deliv > 0, f"Invalid DELIVERED numerics: {r}"
            delivered_by_oid[r["order_id"]] = r

    # Step 5: Compute helper columns
    for r in clean_rows:
        oid = r["order_id"]
        if r["status"] == "REFUNDED":
            assert oid.endswith("-R"), f"Unexpected refund order_id: {oid}"
            base_oid = oid[:-2]
            assert base_oid in delivered_by_oid, f"Refund without parent DELIVERED order: {oid}"
            parent = delivered_by_oid[base_oid]
            assert float(r["gmv"]) < 0 and abs(float(r["gmv"])) <= float(parent["gmv"]) + 1e-6, f"Invalid refund GMV: {r}"
            assert r["promised_minutes"] == parent["promised_minutes"], f"Refund promised_minutes mismatch: {oid}"
            parent_dt = parent["_dt_ist"]
            r["base_order_id"] = base_oid
            r["order_date_ist"] = parent_dt.strftime("%Y-%m-%d")
            r["order_hour_ist"] = str(parent_dt.hour)
            r["is_night"] = str(0 <= parent_dt.hour < 4)
            r["since_launch"] = str(parent_dt >= LAUNCH_IST)
            r["is_on_time"] = ""
            r["parent_created_at_ist"] = parent["created_at"]
        else:
            dt = r["_dt_ist"]
            r["base_order_id"] = oid
            r["order_date_ist"] = dt.strftime("%Y-%m-%d")
            r["order_hour_ist"] = str(dt.hour)
            r["is_night"] = str(0 <= dt.hour < 4)
            r["since_launch"] = str(dt >= LAUNCH_IST)
            if r["status"] == "DELIVERED":
                r["is_on_time"] = str(float(r["delivered_minutes"]) <= float(r["promised_minutes"]))
            else:
                r["is_on_time"] = ""

    # Step 6: Sort deterministically by (created_at, order_id)
    clean_rows.sort(key=lambda x: (x["created_at"], x["order_id"]))

    delivered_rows = [r for r in clean_rows if r["status"] == "DELIVERED"]
    refund_rows = [r for r in clean_rows if r["status"] == "REFUNDED"]
    cancelled_rows = [r for r in clean_rows if r["status"] == "CANCELLED"]

    # Step 7: Write output CSVs
    def write_csv(filename, rows, fieldnames):
        out_path = os.path.join(CLEAN_DIR, filename)
        with open(out_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        return out_path

    all_cols = ORIGINAL_COLS + HELPER_COLS
    refund_cols = ORIGINAL_COLS + HELPER_COLS + REFUND_EXTRA_COLS

    p_all = write_csv("Cleaned_orders.csv", clean_rows, all_cols)
    p_deliv = write_csv("Cleaned_orders_delivered.csv", delivered_rows, all_cols)
    p_ref = write_csv("Cleaned_refunds.csv", refund_rows, refund_cols)

    print("=== CLEANING COMPLETE ===")
    print(f"Raw rows read:                 {total_raw:,}")
    print(f"Raw UTC rows converted to IST: {raw_utc_count:,}")
    print(f"Raw city values standardized:  {raw_city_fixed:,}")
    print(f"Duplicate rows removed:        {dup_removed_total:,} (by status: {dict(dup_removed_by_status)}; by is_test: {dict(dup_removed_by_test)})")
    print(f"Unique test orders removed:    {test_unique_removed:,}")
    print(f"Cleaned_orders.csv:            {len(clean_rows):,} rows -> {p_all}")
    print(f"  DELIVERED:                   {len(delivered_rows):,} rows -> {p_deliv}")
    print(f"  REFUNDED:                    {len(refund_rows):,} rows -> {p_ref}")
    print(f"  CANCELLED:                   {len(cancelled_rows):,} rows")


if __name__ == "__main__":
    main()
