# Veritas Trims — Product Packing Specifications Table

> **How this maps to the system** (checked against the code, 13 Dec 2026):
> - The standard packet size is the product's **`default_units_per_packet`** in the Product Master, in the product's
>   base unit. Packet generation fills packets to that size; only the last packet of an inspection may be smaller
>   (`is_partial_packet`).
> - **Base units** the system accepts: `PCS`, `GROSS`, `METER`, `ROLL`, `SET`. "Units per base unit" is the
>   product's `units_per_base_unit` (144 per gross is the usual convention, never hardcoded).
> - **Mid code** is the family code on the development sample (in use today: `BTN`, `TPS`). `BTN` also selects the
>   button production routing.
> - Once the business team fills in the blanks below, enter each value on the matching products in the Product
>   Master; the table itself is a reference, the system reads the Product Master.

> **Instructions for Veritas Trims Team**:
> Please review and fill in the standard packing limits below (`Standard Units Per Packet/Roll`).
> - **Packaging Rule**: Irrespective of the order quantity, every packet/roll must contain the specified standard amount.
> - **Partial Remainder Rule**: Only the final packet for an inspection/batch can contain the remaining balance (`is_partial_packet = True`).
> - Quantities in the table represent the product's **Base Unit** (e.g. Gross, Meters, Rolls, Pieces).

---

## 1. Buttons (Category: `Button` | Mid Code: `BTN`)
**Base Unit**: `GROSS` (1 Gross = 144 Pieces)

| Product Category | Size / Variant (Ligne / Holes) | Base Unit | Units Per Base Unit (Pcs) | Standard Base Units Per Packet (Gross) | Equivalent Pieces Per Packet | Packaging Type (Bag / Box) | Notes / Exceptions |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Button | 14L - 2H / 4H | GROSS | 144 | | | Polybag | |
| Button | 16L - 2H | GROSS | 144 | | | Polybag | |
| Button | 16L - 4H | GROSS | 144 | | | Polybag | |
| Button | 18L - 2H | GROSS | 144 | | | Polybag | |
| Button | 18L - 4H | GROSS | 144 | | | Polybag | |
| Button | 20L - 2H | GROSS | 144 | | | Polybag | |
| Button | 20L - 4H | GROSS | 144 | | | Polybag | |
| Button | 22L - 2H / 4H | GROSS | 144 | | | Polybag | |
| Button | 24L - 2H | GROSS | 144 | | | Polybag | |
| Button | 24L - 4H | GROSS | 144 | | | Polybag | |
| Button | 28L - 2H / 4H | GROSS | 144 | | | Polybag | |
| Button | 30L - 2H / 4H | GROSS | 144 | | | Polybag | |
| Button | 32L - 4H (4H-32L) | GROSS | 144 | | | Polybag | |
| Button | 36L - 4H | GROSS | 144 | | | Polybag | |
| Button | 40L - 4H | GROSS | 144 | | | Polybag | |
| Button | 4H - 3mm (Special) | GROSS | 144 | | | Polybag | |

---

## 2. Tapes & Webbing (Category: `Tapes` / `Webbing` | Mid Code: `TPS`)
**Base Unit**: `METER` or `ROLL`

| Product Category | Size / Width | Base Unit | Standard Units Per Roll / Packet | Packaging Type (Roll / Spool) | Notes / Exceptions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Tapes | 4mm | METER | | Spool / Roll | |
| Tapes | 6mm (1/4") | METER | | Spool / Roll | |
| Tapes | 10mm (3/8") | METER | | Spool / Roll | |
| Tapes | 12mm (1/2") | METER | | Spool / Roll | |
| Tapes | 20mm (3/4") | METER | | Spool / Roll | |
| Tapes | 25mm (1") | METER | | Spool / Roll | |
| Tapes | 38mm (1.5") | METER | | Spool / Roll | |
| Tapes | 50mm (2") | METER | | Spool / Roll | |

---

## 3. Elastics (Category: `Elastic` | Mid Code: `ELS`)
**Base Unit**: `METER` or `ROLL`

| Product Category | Size / Width | Base Unit | Standard Units Per Roll / Packet | Packaging Type (Roll / Box) | Notes / Exceptions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Elastic | 6mm (1/4") | METER | | Roll | Woven / Knitted |
| Elastic | 10mm (3/8") | METER | | Roll | Woven / Knitted |
| Elastic | 12mm (1/2") | METER | | Roll | Woven / Knitted |
| Elastic | 20mm (3/4") | METER | | Roll | Woven / Knitted |
| Elastic | 25mm (1") | METER | | Roll | Woven / Knitted |
| Elastic | 32mm (1.25") | METER | | Roll | Woven / Knitted |
| Elastic | 38mm (1.5") | METER | | Roll | Woven / Knitted |
| Elastic | 50mm (2") | METER | | Roll | Woven / Knitted |

---

## 4. Labels & Badges (Category: `Label` | Mid Code: `LBL`)
**Base Unit**: `PCS` or `ROLL`

| Product Category | Size / Variant | Base Unit | Standard Units Per Packet | Packaging Type (Packet / Roll) | Notes / Exceptions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Label | Woven Label (Standard) | PCS | | Polybag (e.g. 500 pcs) | Cut & Fold |
| Label | Woven Label (Roll Form) | ROLL | | Roll (e.g. 1000 pcs) | Continuous Roll |
| Label | Printed Label | PCS | | Polybag | |
| Label | Heat Transfer Label | PCS | | Polybag / Sheet | |

---

## 5. Cords & Drawstrings (Category: `Cord` | Mid Code: `CRD`)
**Base Unit**: `METER` or `PCS`

| Product Category | Size / Diameter | Base Unit | Standard Units Per Packet / Spool | Packaging Type | Notes / Exceptions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Cord | 3mm Round | METER | | Spool / Bundle | |
| Cord | 5mm Round | METER | | Spool / Bundle | |
| Cord | Flat Drawstring | METER | | Bundle | |
| Cord | Tipped Cord (Fixed Length) | PCS | | Polybag | Finished drawstring |

---

## 6. Metal Accessories / Eyelets / Rivets (Category: `Hardware` | Mid Code: `HRD`)
**Base Unit**: `PCS` or `GROSS`

| Product Category | Size / Variant | Base Unit | Standard Units Per Packet | Packaging Type | Notes / Exceptions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Eyelet | Standard | GROSS | | Box / Bag | |
| Rivet | Standard | GROSS | | Box / Bag | |
| Buckle / Stopper | Standard | PCS | | Bag | |
