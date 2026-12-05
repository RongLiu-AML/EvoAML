# M1 Packaging, Installation, and Execution Contract

Status: approved implementation target for M1-B. This document defines the
packaging boundary; it does not claim that the current repository already
satisfies it.

## Purpose

M1 replaces repository-root imports and ad hoc path manipulation with one
installable Python distribution. A clean environment must be able to install
the project, import its modules, run its tests, and execute both demonstration
surfaces without relying on the checkout directory being added to `sys.path`.

This slice changes packaging and execution mechanics only. It does not expand
the analytical, data-safety, regulatory, or deployment scope defined by M0.

## Supported Python versions

The supported interpreter contract is:

- Python 3.11; and
- Python 3.12.

The project metadata must declare `requires-python = ">=3.11,<3.13"`. CI must
test both supported minor versions. Other Python versions are unsupported until
they are explicitly added to the metadata, CI matrix, and release evidence.

## Distribution and import identity

- Distribution name: `evoaml`.
- Canonical import package: `evoaml`.
- Initial package version: `0.1.0.dev0`, reflecting prototype maturity.
- Build metadata: repository-root `pyproject.toml`.
- Build backend: `setuptools.build_meta`, with package discovery restricted to
  `src/`.
- Package discovery root: `src/`.

Distribution-name normalization is governed by Python packaging standards, but
documentation and commands use the lowercase spelling `evoaml` consistently.
The repository is not a Python package and `src` is not an import namespace.
Imports such as `from src.core_engine...` are prohibited after M1-B.

## Required source layout

M1-B must produce this package boundary:

The canonical package directory is `src/evoaml/`.

```text
pyproject.toml
src/
  evoaml/
    __init__.py
    compliance_adapter/
      __init__.py
      bsa_sar_generator.py
    core_engine/
      __init__.py
      graph_tracker.py
      temporal_pattern.py
    data_pipeline/
      __init__.py
      anonymizer.py
      graph_builder.py
      ingestor.py
      validation.py
app.py
examples/
  workflow_demo.py
tests/
```

Production modules use absolute imports rooted at `evoaml`, for example:

```python
from evoaml.data_pipeline.graph_builder import HeterogeneousGraphBuilder
```

Tests, `app.py`, and `examples/workflow_demo.py` use the same public package
imports. They must not import through `src`, modify `sys.path`, depend on
`PYTHONPATH`, or assume the current working directory is importable.

M1 does not define a stable public Python API beyond the import paths required
by the existing prototype. API stability and semantic versioning require a
separate contract.

## Dependency boundaries

`pyproject.toml` is the authoritative dependency declaration.

### Runtime dependencies

Runtime dependencies contain only libraries imported by installed application
or package code:

- `networkx` for graph construction and graph heuristics;
- `numpy` for temporal calculations;
- `pandas` for CSV/data-frame handling; and
- `streamlit` for the dashboard execution surface.

M1-B must preserve compatible lower bounds only where the current supported
Python matrix is verified. It must not add an unused dependency. In particular,
`scikit-learn` is not part of the current runtime contract.

### Development and test dependencies

The `dev` optional dependency group contains tools needed to validate the
checkout but not to run the installed prototype. For M1-B this includes
`pytest` and the `build` frontend used for wheel acceptance. Backend tooling
belongs to `[build-system]`, not runtime dependencies.

The canonical installation commands are:

```bash
python -m pip install .
python -m pip install ".[dev]"
```

`requirements.txt` and `requirements-dev.txt` may be removed or retained as
thin compatibility files, but they must not duplicate independently maintained
version lists. If retained, they must delegate to the project metadata (for
example `.` and `.[dev]`) and documentation must identify `pyproject.toml` as
the single source of truth. M1 does not require a production lock file.

## Standard execution surfaces

### Dashboard

From the repository root, after installing the project into the active
environment, the supported dashboard command is:

```bash
python -m streamlit run app.py
```

`app.py` is a repository demonstration adapter, not an importable library API
or production service. It imports only from `evoaml.*` and contains no path
injection. Running it without installing the distribution is unsupported.

### Workflow demo

From the repository root, after installation, the supported workflow command
is:

```bash
python examples/workflow_demo.py
```

The demo imports only from `evoaml.*`, contains no path injection, retains its
fixed seed, and produces the deterministic non-regulatory smoke output defined
by M0-B. It is not an installed console command in M1.

### Tests

From an environment installed with the `dev` extra, the supported test command
is:

```bash
python -m pytest -q
```

Tests must exercise the installed `evoaml` package. CI must install the project
before running tests; adding the repository or `src/` directory to
`PYTHONPATH` is prohibited.

## Clean-environment acceptance procedure

M1-B is accepted only when all steps pass on both Python 3.11 and 3.12 from a
fresh checkout and newly created virtual environment:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install ".[dev]"
python -c "import evoaml; print(evoaml.__name__)"
python -m compileall -q src app.py examples tests
python -m pytest -q
python examples/workflow_demo.py
python -m build
python -m streamlit run app.py \
  --server.headless true \
  --server.port 8501
```

The Streamlit smoke check may be managed by a bounded CI harness, but it must:

1. start the server with a finite timeout;
2. wait for a successful health response;
3. fail if the process exits early or the health check fails; and
4. always terminate the process and clean temporary artifacts.

In addition, the implementation evidence must show:

- `git diff --check` passes;
- no `sys.path` mutation remains in `app.py`, `examples/`, `src/`, or `tests/`;
- no `from src` or `import src` statement remains in those paths;
- tests do not depend on `PYTHONPATH`;
- a wheel builds successfully through the declared PEP 517 backend;
- the built wheel installs into a second clean environment;
- package imports, the workflow smoke test, and the bounded dashboard smoke
  test pass from that wheel-installed environment; and
- the complete M0-B regression suite remains green.

## Failure and scope rules

- Missing installation must fail with a normal import error; scripts must not
  repair the environment by changing module search paths.
- Packaging errors must fail CI before analytical tests are treated as valid.
- The build must not include caches, local environments, tests, documentation,
  or repository-only scripts in the runtime package unless explicitly required
  by the build contract.
- Package installation must not perform network calls other than dependency
  resolution, access data, create user files, or execute the demonstration.
- No M1 change may weaken the M0 input validation, explicit-salt requirement,
  human-review requirement, or non-compliance disclaimers.

## M1-B definition of done

M1-B is complete when the layout, metadata, imports, dependencies, commands,
and clean-environment evidence above agree; Python 3.11 and 3.12 CI pass; and
independent review confirms that the change is packaging-only. Passing M1-B
does not make EvoAML production-ready or validate its AML effectiveness.
