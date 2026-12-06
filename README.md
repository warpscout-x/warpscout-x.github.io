# WarpScout-X distribution

This repository publishes the [WarpScout-X website](https://warpscout-x.github.io/) and
its [AltSource](https://warpscout-x.github.io/apps.json). The
[application repository](https://github.com/warpscout-x/warpscout-x) owns the source code and
builds the iOS, Android, Linux and Windows packages published on GitHub Releases.
Sideloading clients sign the IPA for installation.

| Resource | Location |
| --- | --- |
| Canonical source | `https://warpscout-x.github.io/apps.json` |
| Source identifier | `io.github.warpscout-x.source` |
| App bundle identifier | `io.github.warpscout-x.app` |
| Installation links | `/?client=altstore`, `/?client=sidestore`, `/?client=livecontainer` |

## Local development

Use Python 3.10 or later. Run these commands from the repository root.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/update-source.py --check
python3 -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000/`. The page loads iOS release data from the catalog and platform assets
from `downloads.json`, and the installation buttons always pass the canonical public URL.

To refresh the local catalog from GitHub Releases, run
`python3 scripts/update-source.py` with internet access and review changes to
`apps.json` and `downloads.json`. The tests and `--check` work offline.

`index.html`, `style.css`, `site.js`, and `assets/` are the site. `apps.json` is both the
published feed and the verified release history. The updater and its offline fixtures
live in `scripts/` and `tests/`. The site gallery uses `assets/screenshots/`.

## Publishing a release

1. Set the app's three-part version and increment its positive integer build
   number in `pubspec.yaml`. Build and verify the packages using the application repository's instructions.
   Wait for device validation before pushing the release commit and verify its CI checks.
2. Confirm immutable releases are enabled in the application repository. Create a draft
   release tagged `vMAJOR.MINOR.PATCH` and write release notes. Upload exactly one IPA named
   `WarpScout-X-MAJOR.MINOR.PATCH.ipa`, plus `WarpScout-X-MAJOR.MINOR.PATCH-android-arm64.apk`,
   `WarpScout-X-MAJOR.MINOR.PATCH-linux-x64.tar.gz` and
   `WarpScout-X-MAJOR.MINOR.PATCH-windows-x64.zip`.
   Attach the checksums and any required third-party notices separately.
3. Publish the release as stable. The hourly workflow discovers it within its normal schedule.
   Use **Actions → Update and publish source → Run workflow** on `main` to publish sooner.
4. Check the workflow result, all four download links and the new entry in the public iOS
   catalog. Confirm that the expected version appears when a client refreshes the source.

`downloads.json` is generated from the same immutable release as the latest catalog entry.
The updater checks names, publication status, URLs, sizes and GitHub digests for the three
platform assets. The iOS feed uses the existing IPA verification.

The updater verifies the IPA size and SHA-256, GitHub's digest when provided, bundle
identifier, Mach-O platform, version, build, minimum iOS version, and declared permissions.
It reads selected ZIP members without extracting the archive. Versions sort by numeric
marketing version, newest first. Build numbers must increase across releases. Drafts and
prereleases are excluded. Existing immutable entries with a matching API digest are reused.
Without an API digest, the updater rechecks the bytes. A missing historical release is
logged and retained. Release notes are snapshotted when first indexed.

Permissions apply to the whole app entry, so a change in permissions or the introduction
of an app extension needs a maintainer review before publishing. To add another app, extend
the updater with an explicit bundle identifier, asset selection and independent version
history, then add fixtures for both apps, update the site's app selector if appropriate,
and validate the complete feed before deployment.

## GitHub Pages

Set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. The
workflow runs on pushes to `main`, manually, and hourly at minute 23 UTC. The preparation
job uses a repository-scoped token to commit changed catalog history to `main`. Its Git
push protects against overwriting concurrent changes. The deploy job publishes a
validated artifact to the `github-pages` environment in the same run. It needs Pages
write access and an OIDC token. The hourly poll reads the app repository anonymously.

Keep the site's `main` writable by this workflow's scoped token. Limit the Pages
environment to deployments from `main`. Check GitHub's scheduled workflow status
after long periods without activity. GitHub may delay scheduled runs or disable them
after 60 days without activity in a public repository.

The workflow compares a fingerprint of all public files against the deployed copy.
An unchanged run skips deployment. Select **Redeploy even if the public files are
unchanged** when starting a manual run to force a fresh deployment.
If deployment fails after the catalog commit, the next poll can deploy that same
validated history without re-downloading the IPA.

| Symptom | Check or recovery |
| --- | --- |
| New release is missing | Check the release's stable and immutable flags, tag, asset name, and workflow logs. Run the workflow manually to bypass the schedule. |
| IPA or digest validation fails | Compare the release metadata with the binary. Preserve immutable assets and release a corrected version with a new version and build number. |
| API rate limit or network error | Review GitHub status and retry the workflow once service is available. The previously deployed catalog remains available. |
| Catalog commit is rejected | Check `main`, effective workflow token permissions, and repository rules. Retry if another push advanced `main`. |
| Deployment fails | Check Pages' build source, the `github-pages` environment, and deploy job permissions. Correct the configuration and run the workflow again. |
| Site or catalog needs recovery | Revert the faulty site commit on `main`, preserving valid catalog history. If the catalog itself was edited incorrectly, restore a verified catalog from Git, then run the updater and validate the changes before publishing. An upstream immutable release will be discovered again unless validation rejects it. |

## Client compatibility

| Client | Catalog behavior |
| --- | --- |
| AltStore Classic | Custom sources beginning with 2.0. The site uses the `altstore-classic://source` scheme introduced in 2.2, with a separate `altstore://source` link for 2.0–2.1. Classic uses the first compatible version and verifies the IPA metadata. |
| SideStore | The official `sidestore://source` route opens source addition. The feed includes the version list, iOS limits, declared permissions, and hash used by its decoder. |
| LiveContainer | The singular `livecontainer://source` route opens its Sources tab and attempts to add the catalog. In 3.8.0, its decoder reads `screenshotURLs` and `buildNumber` and uses the first version for the download action. It does not apply the feed's `minOSVersion`, `sha256`, or permission checks in that view. In the combined package, use the LiveContainer link for the container's Sources tab and the SideStore link for the SideStore client. |

The feed includes only iOS screenshots, with image dimensions for AltStore and
SideStore and the URL list used by LiveContainer.
It keeps the source identifier for readers that use that field. Recent AltStore and
SideStore derive their internal identity from the source URL. Keep both values stable.
All target versions read the `versions` array, so app-level legacy version fields are
unnecessary. The feed targets Classic sideloading. AltStore PAL requires a notarized
distribution format.

References: [AltStore source format](https://faq.altstore.io/developers/make-a-source),
[AltStore Classic release notes](https://faq.altstore.io/release-notes/altstore),
[AltStore v2.3 source](https://github.com/altstoreio/AltStore/tree/v2.3),
[SideStore URL schemes](https://docs.sidestore.io/docs/advanced/url-schema),
[SideStore 0.6.4 source](https://github.com/SideStore/SideStore/tree/0.6.4),
[SideStore source types](https://github.com/SideStore/sidestore-source-types),
[LiveContainer Sources](https://www.livecontainer.site/docs/guides/sources/),
[LiveContainer 3.8.0 source](https://github.com/LiveContainer/LiveContainer/tree/3.8.0),
and [GitHub Pages workflows](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
