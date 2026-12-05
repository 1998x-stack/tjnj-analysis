# Repository instructions

- All raw and generated data belong in data/; never commit generated data or large official archives unless explicitly requested.
- Keep regional website details inside src/tjnj/download/<region>.py. Register verified adapters only.
- Preserve official raw bytes, filenames and source URLs. Maintain manifests and hash verification. Be conservative with HTTP requests and respect access restrictions.
- Do not mix edition_year and data_year. Track statistical scope, revisions, units and source locations.
- Add local fixture tests for each adapter or pipeline stage. Run python -m unittest discover -s tests -v before release.
- Do not label placeholder stages as implemented or a partial crawl as complete.
- Keep README and docs/architecture.md consistent with the implemented CLI.
