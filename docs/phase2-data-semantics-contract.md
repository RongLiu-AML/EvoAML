# Phase 2 Data Semantics Contract

## Status and scope

This document specifies the transaction meaning accepted by the current EvoAML
CSV/JSON prototype. It is a documentation contract for the existing ingestion
and validation path; it does not add a data source, change validation behavior,
or authorize production data.

EvoAML remains a research demonstration. Only synthetic or explicitly
authorized, de-identified data is in scope. Ingestion success does not establish
data quality, suspicious activity, legal compliance, or suitability for a
regulatory filing. Every output requires authorized human review.

Out of scope are database connectors, streaming ingestion, schema registries,
currency conversion, identity resolution, case management, regulatory filing,
and production security or governance controls.

## Accepted containers

The supported file containers are:

- UTF-8 JSON whose top-level value is a non-empty array of transaction objects;
- CSV readable by the current pandas parser, with one header row and at least
  one data row.

The `evoaml analyze` CLI selects the parser from a case-insensitive `.json` or
`.csv` filename suffix. Other suffixes are rejected. Direct Python callers use
`MultiSourceIngestor.ingest_json_logs` or `ingest_csv_logs` explicitly.

JSON objects and CSV rows are normalized to the same five-field transaction
shape. Ingestors do not preserve additional input fields.

## Transaction fields

### `sender` — required

- Meaning: source entity identifier for the directed transfer.
- Accepted type after parsing: string.
- Normalization: leading and trailing whitespace is removed.
- Rejected: missing, null, non-string, empty, or whitespace-only values.
- Alias: `from` is accepted only when `sender` is absent.

Identifiers are opaque labels. EvoAML does not verify that an identifier is
unique, stable, de-identified, owned by a particular institution, or mapped to
a real person or account.

### `receiver` — required

- Meaning: destination entity identifier for the directed transfer.
- Accepted type after parsing: string.
- Normalization: leading and trailing whitespace is removed.
- Rejected: missing, null, non-string, empty, or whitespace-only values.
- Alias: `to` is accepted only when `receiver` is absent.

If a canonical field and its alias are both present, the canonical field wins.
The ingestor does not compare the two values or report an alias conflict. A
present but invalid canonical value is rejected; it does not fall back to the
alias.

### `amount` — required

- Meaning: non-negative magnitude of one transaction in a caller-defined,
  dataset-wide unit.
- Accepted input: a real number or a value convertible by Python `float`.
- Normalization: stored as a finite floating-point number.
- Rejected: missing, null, boolean, non-numeric, negative, NaN, or positive or
  negative infinity.
- Zero is accepted.

The input schema has no currency or unit field. EvoAML performs no currency
conversion, scaling, rounding, decimal-precision enforcement, or mixed-unit
detection. Therefore every dataset supplied for one analysis must already use
one consistent amount unit. The caller must not combine currencies or units.
Thresholds such as `--min-amount` are interpreted in that same opaque unit.
Dollar labels in the demonstration UI are illustrative and are not currency
metadata.

### `sector` — optional

- Meaning: caller-supplied category associated with the transaction and copied
  to both endpoint entities for graph evidence.
- Default: literal `General` when the field/column is absent.
- Current normalization: none; supplied values are not trimmed, canonicalized,
  or checked against a vocabulary.

Sector values are labels, not verified industry classifications. Missing CSV
cells and explicit JSON null values are not reliably converted to `General` by
the current implementation. Callers should omit the field/column to request the
default or provide a non-empty string. Validation of blank, null, non-string,
or conflicting sector values is not implemented and remains future work.

### `timestamp` — optional

- Meaning: observed transaction time used by temporal aggregation and bounded
  structuring evidence.
- Accepted: an ISO-8601 date or datetime string accepted by
  `datetime.fromisoformat`; direct Python validation also accepts `date` and
  `datetime` objects and converts them with `isoformat()`.
- A missing field/column, JSON null, or a literal empty string reaching the
  validator is normalized to `null`.
- A blank cell in an existing CSV `timestamp` column is normally parsed by
  pandas as NaN and is rejected as a non-string value; it is not normalized to
  `null` by the current ingestion path.
- A trailing `Z` is accepted for validation as UTC.
- Rejected: non-empty values that are not accepted ISO-8601 dates/datetimes.

The validator checks syntax but preserves an input string rather than
normalizing it. It does not require a timezone, convert offsets, resolve local
time, enforce UTC, or attach source-clock provenance. Downstream temporal
analysis parses timestamps as UTC; naive values are consequently treated as
UTC by that analysis path. A dataset used for time-based comparison should
therefore provide timezone-aware timestamps representing one coherent time
basis, preferably UTC with `Z` or `+00:00`.

If any transaction involving a selected entity has no timestamp, the temporal
series for that entity is reported as insufficient rather than populated with
invented time values. A timestamp is required in practice for time-window
heuristics, even though it is optional for graph-only processing.

## Example inputs

CSV:

```csv
sender,receiver,amount,sector,timestamp
Entity_001,Entity_002,50000,Energy,2024-01-15T09:30:00Z
Entity_002,Entity_003,12000,Logistics,2024-01-16T10:00:00Z
```

Equivalent JSON:

```json
[
  {
    "sender": "Entity_001",
    "receiver": "Entity_002",
    "amount": 50000,
    "sector": "Energy",
    "timestamp": "2024-01-15T09:30:00Z"
  },
  {
    "sender": "Entity_002",
    "receiver": "Entity_003",
    "amount": 12000,
    "sector": "Logistics",
    "timestamp": "2024-01-16T10:00:00Z"
  }
]
```

Aliases may replace the two endpoint names:

```json
[{"from": "Entity_001", "to": "Entity_002", "amount": 50000}]
```

## Record identity and duplicate handling

The current schema has no transaction ID. EvoAML therefore cannot distinguish
an intentional repeated transfer from an accidentally duplicated record.

- Ingestion preserves every valid row/object in input order; it performs no
  deduplication.
- Exact duplicate records are counted and summed independently.
- During graph construction, all records with the same normalized
  `sender`/`receiver` pair are aggregated into one directed edge.
- The edge `weight` is the sum of their amounts and `tx_count` is their count.
- The graph edge retains only the first record's timestamp. The original
  normalized transaction list remains the source for temporal and structuring
  analysis.

Callers are responsible for deduplication before ingestion when source-system
semantics require it. EvoAML must not silently remove records based on matching
field values. A future transaction-ID or deduplication policy requires a new
contract and implementation review.

## Dataset-level assumptions

The current validator checks records independently. It does not verify these
dataset-level properties:

- one currency or amount unit;
- identifier provenance or cross-source namespace collisions;
- chronological ordering or timestamp uniqueness;
- duplicate transaction identity;
- a single timezone convention;
- sector vocabulary consistency;
- completeness, reconciliation, source lineage, or extraction window;
- maximum row count, file size, or resource limits.

The data owner must establish these properties before analysis. EvoAML output
must not describe an unchecked assumption as a validated fact.

## Fail-closed rejection behavior

The complete input is rejected rather than partially analyzed when the current
boundary encounters any of the following:

- missing file or an unsupported CLI filename suffix;
- unreadable, empty, or malformed CSV;
- malformed JSON or a JSON top level that is not an array;
- an empty transaction sequence;
- an invalid `sender`, `receiver`, `amount`, or non-empty `timestamp`;
- a CSV/JSON parse or safe-processing error in the CLI path.

A JSON array element that is not an object is a known fail-closed gap. The JSON
ingestor currently calls `record.get(...)` before the shared validator can
reject that element. A string, number, or array element can therefore raise an
uncaught `AttributeError`, and the CLI does not convert that exception to its
fixed safe error response. This behavior is not a supported partial result or a
successful analysis, but it is not yet the documented safe rejection provided
for validation errors. Callers must provide object elements only; closing this
gap requires a separate implementation and test change.

Expected public CLI/UI failures that reach the current safe-processing handler
use a generic message and must not echo supplied identifiers, raw records, file
contents, or exception details. Library validation errors identify only the
record position and field rule and must not include the rejected value. The
non-object JSON gap above bypasses that handler, so generic failure handling is
not complete for every malformed input.

This boundary is intentionally minimum. The absence of a rejection does not
mean that currencies, duplicates, timezones, sectors, provenance, privacy, or
business semantics were validated.

## Privacy and human-review requirements

- Do not submit production customer data, direct identifiers, credentials, SAR
  material, or other sensitive records.
- De-identification must occur before ingestion in an authorized environment.
  The experimental `DataAnonymizer` is not a complete privacy system; hashing
  requires an explicit salt, and EvoAML does not manage salt storage, rotation,
  or access.
- The repository does not provide access control, encryption, retention or
  deletion enforcement, immutable audit trails, tenant isolation, or incident
  response.
- Graph, temporal, CLI, UI, and narrative outputs are investigation-support
  artifacts only. An authorized human must inspect source quality, evidence,
  limitations, and applicable law before taking action.
- No output is a suspicious-activity finding, compliance determination, SAR
  filing decision, or evidence of real-world detection effectiveness.

## Acceptance criteria for a future implementation change

Any change to these semantics must update this contract and add tests before it
is described as supported. At minimum, tests must cover canonical/alias
precedence, required fields, numeric edge cases, timestamp and timezone policy,
optional-field defaults, duplicate behavior, additional-field handling, and
non-disclosing failures. Expanding formats, units, privacy scope, or operational
use requires separate design and independent review.
