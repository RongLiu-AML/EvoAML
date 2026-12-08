# M5 IBM Transactions for AML Adapter Contract

## Status and purpose

This contract defines the M5 adapter and CLI behavior required to transform a
user-supplied IBM Transactions for AML CSV into EvoAML's existing transaction
contract. It is an implementation specification, not a statement that the
adapter is already present on `main`.

The adapter supports research interoperability only. EvoAML does not distribute
the dataset, endorse a download source, or claim that performance on public or
synthetic data demonstrates real-world AML effectiveness. Users must obtain the
dataset themselves and comply with its license and terms. Outputs remain
investigation-support heuristics subject to authorized human review; they are
not suspicious-activity findings, compliance determinations, or filing
decisions.

Native AMLSim exports that do not use the IBM column layout below are outside
this slice. They require a separately documented schema mapping rather than
silent column guessing.

## Public interfaces

The module `src/evoaml/data_pipeline/adapters.py` will expose:

```python
def adapt_ibm_aml_csv(file_path, max_rows=None):
    """Return validated EvoAML transaction dictionaries."""

def extract_ibm_aml_ground_truth(file_path, max_rows=None):
    """Return the bank-qualified entity IDs on positively labeled rows."""
```

Both functions are read-only: they must not modify the source file or write a
converted copy. They return in-memory values and use only existing runtime
dependencies.

`adapt_ibm_aml_csv` must never read label values or return labels. Ground-truth
access is confined to `extract_ibm_aml_ground_truth` and must not be called by
the CLI analysis path, graph tracker, temporal analyzer, risk fusion, or report
adapter.

## Source CSV contract

Column names are exact and case-sensitive. Whitespace in a header is not
silently normalized. The feature adapter requires:

- `From Bank`
- `Account`
- `To Bank`
- `Account.1`
- `Timestamp`
- `Payment Format`
- at least one of `Amount Paid` or `Amount Received`

`Is Laundering` is optional for feature adaptation and required only by the
ground-truth helper. Additional columns may exist but are not returned.

The implementation may inspect the header to select and validate feature
columns. When reading transaction rows, it must restrict pandas `usecols` to the
required feature columns and the one amount column selected by the priority
rule below. In particular, `adapt_ibm_aml_csv` must not include `Is Laundering`
or the non-selected amount column in its row read even when those columns
exist.

Selected source columns must initially be read as text with pandas' default NA
token conversion disabled. This preserves leading zeroes in bank/account IDs
and lets the adapter distinguish a truly blank cell from non-empty text such as
`NA`, `null`, or `None`. The adapter then performs explicit field-specific
parsing; it must not rely on pandas type inference to accept missing values.

Missing files, unreadable or malformed CSV, duplicate required header names,
missing required columns, and empty selected datasets fail closed.

## Entity mapping

IBM account values are not assumed to be globally unique. Each endpoint is a
deterministic combination of its bank and account:

- `sender` combines `From Bank` and `Account`;
- `receiver` combines `To Bank` and `Account.1`.

Every component is converted to its textual CSV representation and stripped of
leading/trailing whitespace. Missing, pandas-null, empty, or whitespace-only
components are rejected before combination.

To avoid collisions caused by delimiters inside source values, the canonical ID
uses length-prefixed components:

```text
bank:<bank_length>:<bank>|account:<account_length>:<account>
```

Lengths count Unicode code points after trimming. For example, bank `12` and
account `345` become:

```text
bank:2:12|account:3:345
```

The same encoder must be used by feature adaptation and ground-truth
extraction. The adapter does not resolve identities across banks or infer that
two differently encoded endpoints represent the same party.

## Amount mapping and conflicts

EvoAML has one amount field and no currency-conversion layer. The adapter uses
this deterministic priority:

1. use `Amount Paid` when that column exists;
2. otherwise use `Amount Received`;
3. never switch between the two columns on a row-by-row basis because of a
   blank or invalid preferred value.

The selected value must pass the existing finite, non-negative amount rule.
A missing, blank, boolean, non-numeric, negative, NaN, or infinite selected
value rejects the complete selected dataset.

When both columns exist, `Amount Paid` is the selected column and `Amount
Received` is not parsed, validated, compared, or returned. Different paid and
received values are a normal possible result of their respective currencies;
their inequality is not an adapter error. Conversely, a missing or invalid
`Amount Paid` value rejects the complete selected dataset even if the same row
has a valid `Amount Received` value. Fallback is based only on whole-file column
absence, never row content.

This deterministic selection prevents receiving-side values from changing the
detection input, but it does not establish unit comparability.
EvoAML does not read currency metadata, convert currencies, round amounts, or
detect mixed units. The caller must select or prepare a dataset whose chosen
amount column uses values that are meaningfully comparable for the intended
research. `--min-amount` is interpreted in that caller-established unit.

## Timestamp mapping

`Timestamp` maps to `timestamp`. Missing, blank, or pandas-null values are
rejected for this adapter even though timestamp is optional in the generic
EvoAML schema; the public benchmark adapter requires it for reproducible
time-based evaluation.

The adapter accepts:

- an ISO-8601 date or datetime accepted by the existing validator; or
- the common IBM form `YYYY/MM/DD HH:MM`, optionally including `:SS`.

The IBM slash form is parsed strictly and normalized to an ISO-8601 string
before `validate_transactions` is called. The adapter does not invent a
timezone or convert offsets. Naive source timestamps remain naive; users are
responsible for confirming that the selected dataset uses one coherent time
basis.

Any other non-empty timestamp fails closed without including the raw value in
the error.

## Payment-format mapping

`Payment Format` maps to `sector` as an observed categorical label. Its textual
value is trimmed. Missing, pandas-null, empty, or whitespace-only values reject
the complete selected dataset.

This mapping supports grouping and rule evidence only. A payment format is not
an industry sector, verified classification, risk label, or ground truth. The
adapter must not interpret particular formats as suspicious.

## Validation and output

Each adapted row has exactly these keys before final validation:

```python
{
    "sender": "bank:...|account:...",
    "receiver": "bank:...|account:...",
    "amount": 1000.0,
    "sector": "ACH",
    "timestamp": "2022-09-01T00:21:00",
}
```

The complete adapted list is passed once to `validate_transactions`. The
function returns only the validator's normalized list. It must not return a
valid prefix, skip malformed rows, impute required values, deduplicate records,
or include source-only columns.

Expected adapter errors identify the field/column and zero-based row position
when useful, but never include raw field values, entire rows, or file content.

## `max_rows` contract

`max_rows=None` reads all rows. Otherwise, `max_rows` must be an integer greater
than zero; booleans, floats, strings, zero, and negative integers are rejected
before reading transaction rows.

The limit selects the first `max_rows` data rows in file order. The adapter does
not sample, shuffle, or search for valid rows. All selected rows must validate.
If the file has fewer rows, all available rows are used. A header-only file or
an otherwise empty selected dataset is rejected.

The ground-truth helper applies the identical limit and ordering so its result
can be compared with an adaptation performed using the same `max_rows`.

## Ground-truth isolation

`extract_ibm_aml_ground_truth` reads only the endpoint columns and
`Is Laundering`; it does not run detection or return transactions.

Accepted label values are numeric/string `0` and `1`. Missing, blank, boolean,
NaN, infinite, fractional, or other label values fail closed. For every row
labeled `1`, the helper adds both the canonical sender and canonical receiver ID
to a set. Rows labeled `0` add neither. The result may be an empty set when a
valid selected dataset contains no positive row.

The helper produces entity-level reference data derived from transaction-level
labels. This conversion is for offline research evaluation only and is not a
claim that both endpoints are legally suspicious or that a SAR should be filed.

The following separation is mandatory:

```text
feature CSV columns ---> adapt_ibm_aml_csv ---> validate_transactions
                                                    |
                                                    v
                                         heuristic analysis / CLI

label + endpoint columns ---> extract_ibm_aml_ground_truth ---> offline evaluation only
```

No detection score, threshold, ranking, feature, report, or CLI analysis output
may depend on `Is Laundering`.

## CLI contract

`evoaml analyze` gains:

```text
--schema {evoaml,ibm_aml}
```

The default is `evoaml`, preserving existing CSV/JSON behavior.

With `--schema ibm_aml`:

- the input must have a `.csv` suffix;
- `_load_transactions` calls `adapt_ibm_aml_csv` and never the label helper;
- adapted transactions then use the existing `_analyze` path unchanged;
- the output report contains no label or ground-truth field.

Unsupported schema/suffix combinations, missing columns, malformed values, and
adapter validation failures return the existing fixed CLI error, exit code `2`,
and no output report. Argument or error output must not echo raw records,
identifiers, labels, file contents, or rejected values.

No CLI flag for label extraction or evaluation is added in this slice.

## Required tests and acceptance

Tests use only small, synthetic, de-identified CSV strings created in the test
workspace. No public dataset rows, real identifiers, or large fixtures are
committed.

Coverage must include:

- exact column mapping and collision-safe bank/account IDs;
- `Amount Paid` priority and whole-column `Amount Received` fallback;
- acceptance of unequal dual amounts using `Amount Paid`;
- rejection when the selected amount is blank or invalid, without row-level
  fallback to a valid non-selected amount;
- IBM slash timestamp normalization and invalid timestamp rejection;
- payment-format mapping and required-field rejection;
- valid, invalid, and boundary `max_rows` behavior;
- ground-truth entity extraction and invalid-label rejection;
- a test proving feature adaptation and CLI analysis do not read or expose
  `Is Laundering` values;
- end-to-end `evoaml analyze --schema ibm_aml` success;
- fail-closed CLI behavior with no partial report and no raw-value disclosure;
- unchanged default `--schema evoaml` CSV/JSON behavior.

Before handoff, all of the following must pass:

```bash
python -m pytest -q
python -m compileall -q src app.py examples tests
python -m build --wheel
git diff --check
```

The implementation must add no third-party dependency and must not commit any
downloaded, real, or large dataset file.

## Documentation requirement

`README.md` must add a concise three-line example showing that the user first
downloads the IBM dataset outside the repository and then runs, for example:

```bash
# Download the IBM dataset yourself and keep it outside this repository.
python -m pip install .
evoaml analyze ./path/to/ibm-transactions.csv --schema ibm_aml --output report.json
```

The surrounding text must state that the dataset is user-supplied and for
research evaluation only, and repeat the synthetic/public-data, non-compliance,
and human-review boundaries without suggesting production readiness.
