# Data Profile Summary: `retail_orders_demo`

- **Rows:** 183 | **Columns:** 10 | **Memory:** 0.026 MB
- **Duplicate Rows:** 3 (1.64%)
- **Missing Cells:** 7 (0.38%)
- **Constant Columns:** None
- **Near-Constant Columns:** None

## Column Summary

| Column | Dtype | Semantic Type | Missing % | Unique | Mean / Top Value |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `order_id` | `str` | text | 0.0% | 180 | top='ORD-1000' (1.09%) |
| `customer_id` | `str` | categorical | 0.0% | 60 | top='CUST-001' (2.19%) |
| `customer_email` | `str` | categorical | 0.0% | 60 | top='[REDACTED]' (2.19%) |
| `order_date` | `str` | datetime_string | 0.0% | 180 | 2025-01-01 to 2025-12-25 (358d) |
| `region` | `str` | categorical | 0.0% | 5 | top='North' (32.79%) |
| `channel` | `str` | categorical | 0.0% | 3 | top='Web' (47.54%) |
| `units` | `int64` | numeric | 0.0% | 7 | mean=4.25, median=4.00, range=[1.00, 7.00] |
| `revenue` | `str` | numeric_string | 2.73% | 174 | top='$254.23' (1.12%) |
| `cost` | `float64` | numeric | 1.09% | 177 | mean=130.73, median=129.34, range=[60.49, 204.25] |
| `is_returned` | `int64` | boolean_numeric | 0.0% | 2 | mean=0.12, median=0.00, range=[0.00, 1.00] |

## Privacy-Safe Data Dictionary (Provisional Meanings Separated from Observed Metadata)

| Column | Observed Type | Role | Safe Samples | Provisional Meaning (Confidence) |
| :--- | :--- | :--- | :--- | :--- |
| `order_id` | `str` | free_text | ORD-1000, ORD-1001, ORD-1002 | Provisional unstructured text field (order id) (low) |
| `customer_id` | `str` | dimension | CUST-001, CUST-002, CUST-003 | Provisional categorical/grouping dimension (customer id) (medium) |
| `customer_email` | `str` | dimension | [REDACTED - SENSITIVE] | Provisional categorical/grouping dimension (customer email) (medium) |
| `order_date` | `str` | time_index | 2025-01-01, 2025-01-03, 2025-01-05 | Provisional timestamp/date attribute (order date) (medium) |
| `region` | `str` | dimension | North, East, South | Provisional categorical/grouping dimension (region) (medium) |
| `channel` | `str` | dimension | MobileApp, MobileApp, RetailStore | Provisional categorical/grouping dimension (channel) (medium) |
| `units` | `int64` | measure | 3, 7, 2 | Provisional numeric measure representing units (low) |
| `revenue` | `str` | measure | $254.23, $208.99, $155.01 | Provisional numeric measure representing revenue (probable unit: currency) (medium) |
| `cost` | `float64` | measure | 126.69, 132.17, 91.19 | Provisional numeric measure representing cost (probable unit: currency) (medium) |
| `is_returned` | `int64` | dimension | 0, 0, 0 | Provisional categorical/grouping dimension (is returned) (medium) |