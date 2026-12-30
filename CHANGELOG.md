# Changelog
All notable changes to this project will be documented in this file.

The format is based on[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- **Breaking:** write global mean sea-level (GMSL) projections in the new FACTS GMSL layout, `sea_level_change(sample, year, budget_term, source_region)` as float64, for localization by grd-fingerprint. ipccar5 no longer localizes its own output ([PR #14](https://github.com/fact-sealevel/ipccar5/pull/14), [@e-marshall](https://github.com/e-marshall))
- Reorganize the module into `core`, `io` and `service` layers, replacing the separate preprocess, fit, project and postprocess scripts. The CLI and outputs are unchanged ([PR #13](https://github.com/fact-sealevel/ipccar5/pull/13), [@e-marshall](https://github.com/e-marshall))

### Added
- `--global-regions-output-file` for `ipccar5 glaciers`: the global glacier projection split into RGI regions `rgi01`–`rgi18`, using `--glacier-fraction-file` ([PR #14](https://github.com/fact-sealevel/ipccar5/pull/14), [@e-marshall](https://github.com/e-marshall))
- Tests that check each output against the GMSL layout, and `just test` and `just coverage` recipes ([PR #14](https://github.com/fact-sealevel/ipccar5/pull/14), [@e-marshall](https://github.com/e-marshall))
- pytest, run in CI ([PR #13](https://github.com/fact-sealevel/ipccar5/pull/13), [@e-marshall](https://github.com/e-marshall))

### Removed
- **Breaking:** the localization options `--location-file`, `--fingerprint-dir` and `--chunksize`, and the local outputs `--local-output-file`, `--local-gis-output-file`, `--local-ais-output-file`, `--local-wais-output-file` and `--local-eais-output-file` ([PR #14](https://github.com/fact-sealevel/ipccar5/pull/14), [@e-marshall](https://github.com/e-marshall))
- Snapshot tests that compared CLI outputs with the previous release. CI now passes when no tests are collected ([PR #15](https://github.com/fact-sealevel/ipccar5/pull/15), [@e-marshall](https://github.com/e-marshall))


## [0.1.3] - 2026-09-01

### Fixed
- Typo in attrs of gslr dataset written by ipccar5-icesheets ([PR #12](https://github.com/fact-sealevel/ipccar5/pull/12), [@e-marshall](https://github.com/e-marshall)) 


## [0.1.2] - 2026-02-18

### Added
- Multi-architecture build for container added to container registry in CI/CD ([PR #10](https://github.com/fact-sealevel/ipccar5/pull/10), [@e-marshall](https://github.com/e-marshall))

## [0.1.1] - 2026-02-18

### Changed
- Fixed names of CLI args to match other modules ([PR #9](https://github.com/fact-sealevel/ipccar5/pull/9),[@e-marshall](https://github.com/e-marshall))

## [0.1.0] - 2025-12-16
- Initial release
### Added
- Added scripts from original ipccar5/glaciers FACTS module and refactored them to work as a CLICK CLI app.

[Unreleased]: https://github.com/fact-sealevel/ipccar5/compare/v0.1.3...HEAD
[0.1.3]: https://github.com/fact-sealevel/ipccar5/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/fact-sealevel/ipccar5/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/fact-sealevel/ipccar5/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/fact-sealevel/ipccar5/releases/tag/v0.1.0
