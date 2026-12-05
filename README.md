# WarpScout-X distribution

This repository publishes the [WarpScout-X website](https://warpscout-x.github.io/) and
its [AltSource](https://warpscout-x.github.io/apps.json). The
[application repository](https://github.com/warpscout-x/warpscout-x) owns the source code and
builds the IPA published on GitHub Releases. Sideloading clients sign the IPA for installation.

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
python3 scripts/update-source.py
python3 -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000/`. The page loads release data from the local catalog and
the installation buttons always pass the canonical public URL. The update command uses
the public Releases API and needs internet access. Check and test mode work offline.

`index.html`, `style.css`, `site.js`, and `assets/` are the site. `apps.json` is both the
published feed and the verified release history. The updater and its offline fixtures
live in `scripts/` and `tests/`. The app icon and screenshots are copied from the MIT-licensed
[application repository at v1.0.0](https://github.com/warpscout-x/warpscout-x/tree/v1.0.0/assets).
The [release notices](https://github.com/warpscout-x/warpscout-x/releases/tag/v1.0.0) cover
the components distributed in the IPA.

## Publishing a release

1. Set the app's three-part marketing version and increment its positive integer build
   number. Build and verify the device IPA using the application repository's instructions.
2. Confirm immutable releases are enabled in the application repository. Create a draft
   release tagged `vMAJOR.MINOR.PATCH`, write release notes, and upload exactly one IPA named
   `WarpScout-X-MAJOR.MINOR.PATCH.ipa`. Attach the release's third-party notices separately.
3. Publish the release as stable. The hourly workflow discovers it within its normal schedule.
   Use **Actions → Update and publish source → Run workflow** on `main` to publish sooner.
4. Check the workflow result and the new entry in the public catalog. Confirm that its IPA is
   reachable and that the expected version appears when a client refreshes the source.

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

The feed includes current screenshot objects and the URL list used by LiveContainer.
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

### IPA and device checks

The [v1.0.0 IPA](https://github.com/warpscout-x/warpscout-x/releases/tag/v1.0.0)
is 9,967,988 bytes and has SHA-256
`549b33f2a65a6eb74f97274c1a7a530286f297bfabefc6de2ce315092f0f0c06`.
The archived app is an iOS ARM64 executable named `WarpScout`, build `1`, with an iOS 17.0
deployment target. Its ad-hoc signature declares empty entitlements. The app has no privacy
usage descriptions, embedded frameworks, app extensions, or embedded provisioning profile.
Client re-signing can add signing entitlements specific to the installation.

WarpScout-X stores its WARP account and key in a device-only, non-synchronizing Keychain
item. Keep the same signing identity and installed app when testing in-place updates.
LiveContainer runs guest apps in its host environment and allocates Keychain access groups
to data containers. Test with the same container and verify Keychain access after each
update. Treat the LiveContainer host as trusted when using real account data. The app
ships no App Groups entitlement. The guest sandbox and Keychain behavior are controlled
by the host. LiveContainer's JIT-less mode signs guest executables. The app links the
Go runtime statically, and its behavior under LiveContainer's in-process loading remains
a device test. See [LiveContainer architecture](https://github.com/LiveContainer/LiveContainer/tree/3.8.0#how-does-it-work).

Run these checks on an iPhone and record iOS and client versions with the results:

- Open each HTTPS installation link in Safari, approve the client prompt, and add the source.
- In AltStore Classic, SideStore, and LiveContainer, confirm the app name, icon, screenshots,
  version, and build where displayed. Verify manual Source URL entry as well.
- Install and launch the app through each client. In LiveContainer, test both the standalone
  and combined packages where available. Confirm JIT-less launch, account persistence after
  relaunch, and a small scan and profile export with a disposable test account.
- When a second real release is available, refresh each source and update in place. Check
  that app settings and Keychain access survive. In LiveContainer, reuse the existing guest
  app and data container. Document the install or replacement path the client actually offers.

The catalog and deep links were checked against client documentation and source code.
The checklist above tracks device installation, launch, and update separately.
