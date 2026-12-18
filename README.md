# KRIMSON Technologies — Hotel Stay Billing Tool

## How to run
Run the billing program (Python 3.10+, standard library only):

    python bill.py stays.csv

This creates `bills.json`, `rejects.csv`, and prints a per-property summary in rupees.

Run the unit tests:

    python -m unittest test_bill.py

## Assumptions
- All money math uses integer paise with round-half-up via `(numerator + denominator // 2) // denominator`; no floats are used.
- `booking_id` and `property` values are trimmed of surrounding whitespace (`property` is uppercased).
- Negative `extras_paise` values are rejected as invalid.
- A duplicate `booking_id` only marks the ID as seen after the first valid row passes validation.

## Changes for 10 lakh (1,000,000) rows
- Stream rows and write `rejects.csv` and `bills.json` incrementally (or use JSON Lines) instead of holding all records in memory.
- Store `seen_ids` in a disk-backed SQLite database or key-value store if memory is constrained.
- Compute property summaries on the fly during the single pass.

## AI Tool Usage
I used Gemini only to confirm the integer round-half-up division formula `(numerator + denominator // 2) // denominator` without using floating-point math.
