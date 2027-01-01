# Development and releases · Withings Local Manager

[Česky](CONTRIBUTING.cs.md) · [User guide](README.md) · [CI workflow](.github/workflows/checks.yml)

**Merging into `main` runs the checks and prepares downloadable packages.** A maintainer creates the tag and publishes the GitHub Release manually.

## From change to release

1. Start a short-lived branch such as `feature/change-name` from the latest `develop`. Open a pull request into `develop`. Describe the change and how you tested it. Use fictional data. Keep personal measurements, credentials and private backups out of the repository.
2. When preparing a release, update the version and [changelog](CHANGELOG.md) on `develop`. Open a pull request from `develop` into `main` and review the full diff against the public branch.
3. Merge after the checks pass. In **Actions → Checks**, wait for the run on the new `main` commit. Record its SHA for the tag.

## When CI runs

| GitHub event | Checks and package verification | Downloadable packages |
| --- | --- | --- |
| Push to `feature/*` without an open pull request | No | No |
| Open or update a pull request targeting `develop` or `main` | Yes | No |
| Push to `develop` | Yes | No |
| Push to `main`, including a merge | Yes | On success |
| Push a `v*` tag | Yes, including a version check | On success |

The `package` job waits for `tests`, `esphome`, `hacs`, `hassfest`. It builds the packages from the checked commit and verifies SHA-256 checksums. If a check fails, fix the cause on `develop` before proceeding. A local merge alone does not trigger GitHub Actions.

## Protected release branch

The GitHub ruleset **Develop to main** requires a pull request and six passing checks on `main`. The [release-source check](.github/workflows/release-source.yml) verifies that the source is this repository's `develop` branch. The other five checks are `tests`, `esphome`, `hacs`, `hassfest` and `package`. Keep `main` as the public default branch. Work on `develop` or open feature pull requests into it.

Use a merge commit for the release pull request. After merging, with a clean working tree, run the following to bring the merge commit back to `develop` before starting the next change.

```sh
git fetch origin
git switch develop
git merge --ff-only origin/develop
git merge --ff-only origin/main
git push origin develop
```

If the branches have diverged, merge `origin/main` into the updated `develop`, resolve conflicts and run the checks. Never force-push to synchronize them.

## Prepare a version

1. Version the manager and both ESPHome components together. Use [manifest.json](custom_components/withings_local_manager/manifest.json) as the source. Update `__init__.py`, `node.txt`, `panel.js` and [control.h](esphome/components/withings_manager/control.h) to match. Check tag references in the guides too.
2. Run `python -m unittest discover -s tests`. The [version test](tests/test_release.py) compares the manifest with the panel, template, firmware and changelog.
3. With ESPHome installed, run `python tests/check_esphome.py`. Use the local component source until the tag exists. CI validates the example configurations. Verify firmware compilation and physical scale behavior separately.

To reproduce the packages locally, run `python tools/package.py packages` from the repository root. The script reads committed files from `HEAD`. The destination directory `packages` must not already exist.

### Upgrade check from v0.15.0

Use Python 3.14 with Home Assistant Core 2026.12.3. Save the [published Manager ZIP](https://github.com/rkotulan/ha-withings-local-manager/releases/download/v0.15.0/withings-local-manager-0.15.0.zip) beside the packages directory. The script verifies the old SHA-256 and runs code from both releases. Use only a trusted candidate built from the commit under review.

```sh
python tests/upgrade_smoke.py withings-local-manager-0.15.0.zip packages/withings-local-manager-0.16.0.zip
```

Each stage runs in a separate process with temporary HA storage and a simulated ESPHome service. Both read-only and managed installations cover stable sensor IDs, backup restoration, storage failure and a lost acknowledgement. Check Marketplace installation and physical weighing separately.

## Publish on GitHub

- [ ] Create a `vX.Y.Z` tag on the verified `main` commit and push only that tag. For example, version `0.16.0` uses `v0.16.0`. A version mismatch fails the `package` job.
- [ ] In **Actions → Checks**, select the tag run and check its commit SHA. After it passes, download `withings-local-<SHA>` and extract the outer artifact.
- [ ] In the extracted directory run `sha256sum --check SHA256SUMS.txt`. In PowerShell, compare `Get-FileHash -Algorithm SHA256 -Path *.zip` with the corresponding entry in `SHA256SUMS.txt`.
- [ ] In **Releases**, draft a release for the existing tag. Use the changelog entry for this version and attach `withings-local-manager-<version>.zip`, `body-smart-esphome-<version>.zip` and `SHA256SUMS.txt`. Keep both ZIPs intact. Verify that ESPHome can fetch the components from the new tag before publishing. Keep private firmware out of the release.
- [ ] Publish and verify both a fresh installation and an upgrade through Marketplace or HACS. Check that the panel loads and a new reading arrives from an activated scale.
