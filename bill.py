import csv
import datetime
import json
import sys
from collections import defaultdict
from pathlib import Path


def div_round_half_up(numerator: int, denominator: int) -> int:
    """
    Divides two integers and rounds half up (0.5 always goes up)
    without using floating-point arithmetic.
    Works for non-negative and negative numerators with a positive denominator.
    """
    if denominator <= 0:
        raise ValueError("Denominator must be positive")
    if numerator >= 0:
        return (numerator + denominator // 2) // denominator
    # For negative numbers, mirror around zero so .5 goes toward +infinity or away from zero.
    # For billing totals/charges, values are non-negative.
    return -((-numerator + denominator // 2 - (1 if denominator % 2 == 0 else 0)) // denominator)


def parse_non_negative_int(value: str, field_name: str, allow_blank: bool = False) -> int:
    raw = (value or "").strip()
    if raw == "":
        if allow_blank:
            return 0
        raise ValueError(f"{field_name} is blank")
    # Reject decimals or non-digits (allow optional leading '-' only to give a clearer message)
    if raw.startswith("-"):
        if raw[1:].isdigit():
            raise ValueError(f"{field_name} is negative")
        raise ValueError(f"{field_name} is not a whole number")
    if not raw.isdigit():
        raise ValueError(f"{field_name} is not a whole number")
    return int(raw)


def parse_iso_date(value: str, field_name: str) -> datetime.date:
    raw = (value or "").strip()
    if len(raw) != 10 or raw[4] != "-" or raw[7] != "-":
        raise ValueError(f"{field_name} is not in YYYY-MM-DD format")
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"{field_name} is not a valid calendar date") from exc


def format_rupees(paise: int) -> str:
    """Formats integer paise into a string with two decimal places without floats."""
    sign = "-" if paise < 0 else ""
    abs_paise = abs(paise)
    rupees = abs_paise // 100
    rem = abs_paise % 100
    return f"{sign}{rupees}.{rem:02d}"


def calculate_bill(row: dict, seen_ids: set[str]) -> tuple[dict | None, str | None, str]:
    """
    Validates a single CSV row and computes its bill.
    Returns: (bill_dict_or_None, reject_reason_or_None, booking_id)
    """
    booking_id = (row.get("booking_id") or "").strip()
    if not booking_id:
        return None, "booking_id is blank", ""

    if booking_id in seen_ids:
        return None, "duplicate booking_id", booking_id

    try:
        check_in = parse_iso_date(row.get("check_in", ""), "check_in")
        check_out = parse_iso_date(row.get("check_out", ""), "check_out")
    except ValueError as e:
        return None, str(e), booking_id

    nights = (check_out - check_in).days
    if nights < 1:
        return None, "check_out must be after check_in", booking_id

    try:
        rate_paise = parse_non_negative_int(row.get("rate_paise", ""), "rate_paise", allow_blank=False)
        discount_pct = parse_non_negative_int(row.get("discount_pct", ""), "discount_pct", allow_blank=True)
        if discount_pct > 100:
            raise ValueError("discount_pct is above 100")
        extras_paise = parse_non_negative_int(row.get("extras_paise", ""), "extras_paise", allow_blank=True)
    except ValueError as e:
        return None, str(e), booking_id

    # Mark booking_id as seen only after it passes all validation
    seen_ids.add(booking_id)

    prop = (row.get("property") or "").strip().upper()
    guest = (row.get("guest") or "").strip()

    # 1. Room charge = nights * rate * (100 - discount) / 100, rounded half up to nearest paisa
    room_taxable_paise = div_round_half_up(nights * rate_paise * (100 - discount_pct), 100)

    # 2. Room GST rate: based on 1-night discounted rate (<= Rs 7,500 i.e. 750000 paise -> 5%, else 18%)
    discounted_nightly_paise = div_round_half_up(rate_paise * (100 - discount_pct), 100)
    room_gst_pct = 5 if discounted_nightly_paise <= 750000 else 18

    # 3. Room GST & Extras GST (rounded half up to nearest paisa)
    room_gst_paise = div_round_half_up(room_taxable_paise * room_gst_pct, 100)
    extras_gst_paise = div_round_half_up(extras_paise * 5, 100)

    # 4. Total rounded half up to nearest rupee (100 paise)
    unrounded_total = room_taxable_paise + room_gst_paise + extras_paise + extras_gst_paise
    total_paise = div_round_half_up(unrounded_total, 100) * 100
    round_off_paise = total_paise - unrounded_total

    bill = {
        "booking_id": booking_id,
        "property": prop,
        "guest": guest,
        "nights": nights,
        "room_taxable_paise": room_taxable_paise,
        "room_gst_pct": room_gst_pct,
        "room_gst_paise": room_gst_paise,
        "extras_paise": extras_paise,
        "extras_gst_paise": extras_gst_paise,
        "round_off_paise": round_off_paise,
        "total_paise": total_paise,
    }
    return bill, None, booking_id


def process_stays(csv_path: str, bills_out: str = "bills.json", rejects_out: str = "rejects.csv") -> None:
    bills: list[dict] = []
    rejects: list[dict] = []
    seen_ids: set[str] = set()

    with open(csv_path, mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for line_num, row in enumerate(reader, start=2):
            bill, reason, booking_id = calculate_bill(row, seen_ids)
            if reason is not None:
                rejects.append({"line": line_num, "booking_id": booking_id, "reason": reason})
            else:
                bills.append(bill)

    # Sort bills by booking_id
    bills.sort(key=lambda b: b["booking_id"])

    with open(bills_out, mode="w", encoding="utf-8") as f:
        json.dump(bills, f, indent=2)

    with open(rejects_out, mode="w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["line", "booking_id", "reason"])
        writer.writeheader()
        writer.writerows(rejects)

    # Print summary per property
    summary = defaultdict(lambda: {"stays": 0, "nights": 0, "taxable": 0, "gst": 0, "total": 0})
    for b in bills:
        p = summary[b["property"]]
        p["stays"] += 1
        p["nights"] += b["nights"]
        p["taxable"] += b["room_taxable_paise"] + b["extras_paise"]
        p["gst"] += b["room_gst_paise"] + b["extras_gst_paise"]
        p["total"] += b["total_paise"]

    for prop_code in sorted(summary.keys()):
        s = summary[prop_code]
        print(
            f"{prop_code} | stays: {s['stays']} | nights: {s['nights']} | "
            f"taxable: Rs {format_rupees(s['taxable'])} | "
            f"GST: Rs {format_rupees(s['gst'])} | "
            f"total: Rs {format_rupees(s['total'])}"
        )


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python bill.py <stays.csv>", file=sys.stderr)
        sys.exit(1)
    csv_path = sys.argv[1]
    if not Path(csv_path).exists():
        print(f"Error: file not found: {csv_path}", file=sys.stderr)
        sys.exit(1)
    process_stays(csv_path)


if __name__ == "__main__":
    main()