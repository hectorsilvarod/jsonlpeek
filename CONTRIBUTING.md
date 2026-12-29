# Contributing to jsonlpeek

Thanks for considering a contribution!

## Design principles

1. **Zero runtime dependencies**: Everything runs on the Python 3.9+ standard library.
2. **Offline and private by default**: Generated HTML files make zero network requests and embed no external fonts, scripts, or stylesheets.
3. **Resilient parsing**: Real-world logs contain truncated lines, mixed schemas, and non-object JSON values. Handle them gracefully without crashing.
4. **Safe output**: Untrusted log values must be escaped properly in generated HTML and scripts.

## Local development

No virtual environment or package install is required to run the test suite:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

To install in editable mode:

```sh
pip install -e .
```

## Submitting a PR

- Keep changes focused and small.
- Add or update unit tests in `tests/`.
- Run the full test suite and verify the CLI on `examples/` before opening a PR.
- Keep code compatible with Python 3.9+ (`from __future__ import annotations`).

## Enabling continuous integration

The GitHub Actions workflow is included as [docs/ci-workflow.yml](docs/ci-workflow.yml) but is not active. To enable it, copy it to .github/workflows/ci.yml and push that change using an account or token with the workflow permission:

```sh
mkdir -p .github/workflows
cp docs/ci-workflow.yml .github/workflows/ci.yml
git add .github/workflows/ci.yml
git commit -m "Enable CI"
git push
```

You can also create .github/workflows/ci.yml directly on GitHub and paste in the contents.
