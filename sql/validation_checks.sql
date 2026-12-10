-- Validation checks for the customers table.
-- Every check returns the VIOLATING rows: zero rows means the check passed.
-- Format: a "-- name: <check_name>" line starts a check; it ends at the next one.

-- name: duplicate_email_ignoring_case
-- Same email written with different letter case must not exist twice.
SELECT lower(email) AS email_key, COUNT(*) AS copies
FROM customers
GROUP BY lower(email)
HAVING COUNT(*) > 1;

-- name: missing_required_fields
-- Required fields must hold real text, not empty strings.
SELECT email, name, phone, date
FROM customers
WHERE trim(email) = '' OR trim(name) = '' OR trim(phone) = '' OR trim(date) = '';

-- name: phone_not_digits_only
-- The cleaning rule keeps digits only; anything else slipped through.
SELECT email, phone
FROM customers
WHERE phone GLOB '*[^0-9]*';

-- name: invalid_date
-- Dates must look like YYYY-MM-DD and be real calendar dates.
-- SQLite's date() rolls 2026-02-30 over to 2026-03-02 instead of returning NULL,
-- so a valid date must also survive the round trip unchanged.
SELECT c.email, c.date
FROM customers AS c
WHERE c.date NOT GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
   OR date(c.date) IS NULL
   OR date(c.date) <> c.date;

-- name: review_amount_outliers
-- Review item, not a failure: amounts above 3x the average of the OTHER rows.
-- (Comparing with an average that includes the row itself can never fire on
-- small tables: one value can be at most n times the average of n values.)
-- Negative amounts are legitimate: the cleaner reads "(1,200.75)" as a refund.
SELECT c.email, c.amount
FROM customers AS c
WHERE c.amount > 3 * (
    SELECT AVG(o.amount) FROM customers AS o WHERE o.email <> c.email
);

-- name: load_ledger_mismatch
-- Each run's "inserted" count must equal the customers first created by that run.
SELECT r.run_id, r.inserted, COUNT(c.email) AS rows_first_loaded_by_run
FROM load_runs AS r
LEFT JOIN customers AS c ON c.first_run_id = r.run_id
GROUP BY r.run_id, r.inserted
HAVING r.inserted <> COUNT(c.email);
