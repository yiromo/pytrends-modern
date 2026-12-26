# pytrends-modern

An unofficial Google Trends client published to PyPI as `pytrends-modern`.
Import it as `pytrends_modern`.

## Development

```bash
pip install -e ".[dev,all]"
python -m camoufox fetch
pytest
pytest --no-cov
pytest tests/test_basic.py::TestTrendReq::test_initialization
pytest --integration
black --check pytrends_modern/ tests/
ruff check pytrends_modern/ tests/
mypy pytrends_modern/ --ignore-missing-imports
```

Default tests mock Google requests. Mark live tests with `@pytest.mark.integration` and run them with `pytest --integration`.

Keep browser imports lazy so the base package and `TrendsScraper` can be imported without installing the `browser` extra.
Keep `test_space/` independent. Its comparison package pulls another browser driver into the library lockfile if included in the uv workspace.
Use Google-style docstrings with `Args:`, `Returns:`, `Raises:` and a `>>>` example on public methods. Use type hints throughout.
Add new endpoints to `pytrends_modern/config.py`.
Move code to a new module when a Python file grows past 300 lines.

## Read when relevant

- For request parsing, cache behavior and browser configuration, read `.claude/rules/requests.md`.
- For Trending Now exports, read `.claude/rules/csv.md`.
- For persistent profiles, see [Profile Management](README.md#profile-management-cli).

## Releases

Update the version in `pyproject.toml` and `pytrends_modern/__init__.py`, refresh `uv.lock`, and update `CHANGELOG.md`.
Tag the release commit with `vX.Y.Z`. Build with `python -m build` in a clean checkout.
Run `twine check` and `twine upload` with the two exact paths for this release’s wheel and source archive. The local distribution directory may contain older releases.
