#!/usr/bin/env python3
"""Build the WarpScout-X AltSource from immutable GitHub release assets."""

import argparse
from datetime import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import struct
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile
from xml.parsers.expat import ExpatError
import zlib

ROOT = Path(__file__).resolve().parents[1]
REPO = "warpscout-x/warpscout-x"
API = f"https://api.github.com/repos/{REPO}/releases"
BASE = "https://warpscout-x.github.io/"
BUNDLE = "io.github.warpscout-x.app"
SOURCE = "io.github.warpscout-x.source"
ICON = BASE + "assets/AppIcon.png"
SCREENSHOTS = [
    {"imageURL": BASE + "assets/screenshots/ios-language-2.3.jpg", "width": 588, "height": 1280},
    {"imageURL": BASE + "assets/screenshots/ios-scanning.jpg", "width": 1177, "height": 2560},
    {"imageURL": BASE + "assets/screenshots/ios-results-2.1.jpg", "width": 1177, "height": 2560},
    {"imageURL": BASE + "assets/screenshots/ios-settings-2.2.jpg", "width": 588, "height": 1280},
]
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"
OS_VERSION = r"[1-9][0-9]{0,2}\.[0-9]{1,3}(?:\.[0-9]{1,3})?"
BUILD = r"[1-9][0-9]{0,8}"
SHA256 = r"[0-9a-f]{64}"
DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
MAX_IPA = 256 * 1024 * 1024
PLATFORM_SUFFIXES = {"android": "-android-arm64.apk", "linux": "-linux-x64.tar.gz",
                     "windows": "-windows-x64.zip"}
MAX_PLIST = 1024 * 1024
TIMEOUT = 30


class CatalogError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CatalogError(message)


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def version_key(version):
    return tuple(map(int, version.split(".")))


def ipa_url(version):
    return f"https://github.com/{REPO}/releases/download/v{version}/WarpScout-X-{version}.ipa"


def make_downloads(version, release):
    number = version["version"]
    assets = {}
    if version_key(number)[0] >= 2:
        require(release is not None, f"v{number}: missing release for platform downloads")
        for platform, suffix in PLATFORM_SUFFIXES.items():
            filename = f"WarpScout-X-{number}{suffix}"
            url = ipa_url(number).removesuffix(".ipa") + suffix
            matches_name = [asset for asset in release["assets"] if asset.get("name") == filename]
            require(len(matches_name) == 1, f"v{number}: expected one {platform} asset")
            asset = matches_name[0]
            require(asset.get("state") == "uploaded" and asset.get("browser_download_url") == url,
                    f"v{number}: unexpected {platform} asset state or URL")
            digest = asset.get("digest")
            require(matches("sha256:" + SHA256, digest), f"v{number}: missing {platform} SHA-256")
            assets[platform] = {"url": url, "size": asset.get("size"),
                                "sha256": digest.removeprefix("sha256:")}
    document = {"version": number, "assets": assets}
    validate_downloads(document, version)
    return document


def validate_downloads(document, version):
    number = version["version"]
    require(isinstance(document, dict) and document.get("version") == number,
            "The platform downloads and iOS catalog versions differ")
    assets = document.get("assets")
    expected = PLATFORM_SUFFIXES.keys() if version_key(number)[0] >= 2 else set()
    require(isinstance(assets, dict) and assets.keys() == expected,
            "Unexpected platform download list")
    for platform, asset in assets.items():
        require(isinstance(asset, dict), f"Invalid {platform} asset")
        url = ipa_url(number).removesuffix(".ipa") + PLATFORM_SUFFIXES[platform]
        size = asset.get("size")
        require(asset.get("url") == url and type(size) is int and size > 0
                and matches(SHA256, asset.get("sha256")), f"Invalid {platform} download metadata")


def check_date(value):
    require(matches(DATE, value), "Expected an ISO 8601 UTC publication timestamp")
    datetime.fromisoformat(value)


def releases():
    url = f"{API}?per_page=100&page=1"
    seen = set()
    while url:
        require(matches(re.escape(API) + r"\?(?:per_page=100&page=[1-9][0-9]*|page=[1-9][0-9]*&per_page=100)", url),
                "Unexpected GitHub pagination URL")
        require(url not in seen and len(seen) < 1000, "Invalid GitHub pagination sequence")
        seen.add(url)
        request = Request(url, headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "WarpScout-X-AltSource",
        })
        with urlopen(request, timeout=TIMEOUT) as response:
            data = response.read(16 * 1024 * 1024 + 1)
            require(len(data) <= 16 * 1024 * 1024, "GitHub release response is too large")
            page = json.loads(data)
            require(isinstance(page, list), "Expected a GitHub Releases JSON array")
            yield from page
            links = response.headers.get("Link", "")
            next_link = re.search(r'<([^>]+)>;\s*rel="next"', links)
            url = next_link.group(1) if next_link else None


def release_metadata(release):
    require(isinstance(release, dict), "Invalid release object")
    require(all(type(release.get(key)) is bool for key in ("draft", "prerelease")),
            "Missing draft or prerelease flag")
    if release["draft"] or release["prerelease"]:
        return None

    tag = release.get("tag_name")
    require(matches("v" + VERSION, tag), "Expected a stable tag of the form vMAJOR.MINOR.PATCH")
    require(release.get("immutable") is True, f"{tag}: publish as an immutable release")
    assets = release.get("assets")
    require(isinstance(assets, list) and all(isinstance(asset, dict) for asset in assets),
            f"{tag}: invalid asset list")
    ipas = [asset for asset in assets if str(asset.get("name", "")).lower().endswith(".ipa")]
    require(len(ipas) == 1, f"{tag}: expected exactly one IPA, got {len(ipas)}")
    asset = ipas[0]
    version = tag[1:]
    url = ipa_url(version)
    require(asset.get("name") == url.rsplit("/", 1)[1] and asset.get("browser_download_url") == url,
            f"{tag}: unexpected IPA filename or download URL")
    require(asset.get("state") == "uploaded", f"{tag}: IPA upload is incomplete")
    size = asset.get("size")
    require(type(size) is int and 0 < size <= MAX_IPA, f"{tag}: invalid IPA size")
    digest = asset.get("digest")
    require(digest is None or matches("sha256:" + SHA256, digest), f"{tag}: invalid GitHub digest")
    date, notes = release.get("published_at"), release.get("body")
    check_date(date)
    require(isinstance(notes, str) and notes.strip(), f"{tag}: missing release notes")
    return {
        "version": version,
        "date": date,
        "localizedDescription": notes.rstrip(),
        "downloadURL": url,
        "size": size,
    }, digest


def download(url, size, target):
    digest = hashlib.sha256()
    remaining = size
    request = Request(url, headers={"User-Agent": "WarpScout-X-AltSource"})
    with urlopen(request, timeout=TIMEOUT) as response:
        while chunk := response.read(min(1024 * 1024, remaining + 1)):
            remaining -= len(chunk)
            require(remaining >= 0, "IPA is larger than the GitHub asset size")
            target.write(chunk)
            digest.update(chunk)
    require(remaining == 0, "IPA is smaller than the GitHub asset size")
    return digest.hexdigest()


def inspect_executable(executable, min_os):
    # xtool ships a single little-endian iOS ARM64 executable.
    require(len(executable) >= 32, "Truncated Mach-O header")
    magic, cpu, _, kind, count, size, _, _ = struct.unpack_from("<8I", executable)
    require((magic, cpu, kind) == (0xFEEDFACF, 0x0100000C, 2), "Expected an ARM64 Mach-O executable")
    require(32 + size <= len(executable) and count <= size // 8, "Invalid Mach-O load commands")
    pos = 32
    platform = None
    entitlements = {}
    for _ in range(count):
        require(pos + 8 <= 32 + size, "Truncated Mach-O load command")
        command, length = struct.unpack_from("<II", executable, pos)
        require(8 <= length <= 32 + size - pos, "Invalid Mach-O load command size")
        if command == 0x32:  # LC_BUILD_VERSION
            require(length >= 24 and platform is None, "Invalid Mach-O build version")
            platform, minimum = struct.unpack_from("<II", executable, pos + 8)
            components = version_key(min_os)
            expected = (components[0] << 16) | (components[1] << 8) | (components[2] if len(components) == 3 else 0)
            require(platform == 2 and minimum == expected, "Mach-O does not match the iOS deployment target")
        if command == 0x1D:  # LC_CODE_SIGNATURE
            require(length == 16, "Invalid Mach-O signature command")
            offset, length_of_signature = struct.unpack_from("<II", executable, pos + 8)
            require(offset + length_of_signature <= len(executable), "Truncated Mach-O signature")
            entitlements = signature_entitlements(executable[offset:offset + length_of_signature])
        pos += length
    require(platform == 2 and pos == 32 + size, "Missing iOS build version or invalid Mach-O command table")
    return sorted(entitlements)


def signature_entitlements(signature):
    require(len(signature) >= 12, "Truncated code-signature SuperBlob")
    magic, length, count = struct.unpack_from(">III", signature)
    require(magic == 0xFADE0CC0 and 12 + count * 8 <= length <= len(signature),
            "Invalid code-signature SuperBlob")
    xml = None
    der = False
    for index in range(count):
        slot, offset = struct.unpack_from(">II", signature, 12 + index * 8)
        if slot not in (5, 7):
            continue
        require(12 + count * 8 <= offset <= length - 8, "Invalid entitlement slot")
        blob_magic, blob_size = struct.unpack_from(">II", signature, offset)
        require(8 <= blob_size <= min(length - offset, MAX_PLIST), "Invalid entitlement blob size")
        if slot == 5:
            require(xml is None and blob_magic == 0xFADE7171, "Invalid XML entitlement blob")
            xml = plistlib.loads(signature[offset + 8:offset + blob_size])
            require(isinstance(xml, dict), "Expected an entitlement dictionary")
        else:
            require(not der and blob_magic == 0xFADE7172, "Invalid DER entitlement blob")
            der = True
    require(not der or xml is not None, "DER-only entitlements require a catalog review")
    return xml or {}


def inspect_ipa(file, expected_version):
    with zipfile.ZipFile(file) as archive:
        members = archive.infolist()
        names = {entry.filename for entry in members}
        require(len(names) == len(members), "IPA contains duplicate ZIP entries")
        for entry in members:
            path = PurePosixPath(entry.filename)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in entry.filename,
                    "IPA contains an unsafe ZIP path")
        bundles = {path.parts[1] for path in map(PurePosixPath, names)
                   if len(path.parts) >= 2 and path.parts[0] == "Payload" and path.parts[1].endswith(".app")}
        require(len(bundles) == 1, "IPA must contain one Payload app")
        root = f"Payload/{bundles.pop()}/"
        require(not any(any(part.endswith(".appex") for part in PurePosixPath(name).parts)
                        for name in names if name.startswith(root)),
                "App extensions require a catalog permissions review")
        info_path = root + "Info.plist"
        require(info_path in names, "IPA is missing the app Info.plist")
        require(0 < archive.getinfo(info_path).file_size <= MAX_PLIST, "Invalid Info.plist size")
        info = plistlib.loads(archive.read(info_path))
        require(isinstance(info, dict), "Expected an Info.plist dictionary")
        require(info.get("CFBundleIdentifier") == BUNDLE, "IPA bundle identifier does not match")
        require(info.get("CFBundleShortVersionString") == expected_version, "Release tag and IPA version differ")
        require(info.get("CFBundlePackageType") == "APPL", "Expected an iOS application bundle")
        build, min_os = info.get("CFBundleVersion"), info.get("MinimumOSVersion")
        require(matches(BUILD, build), "Expected a positive integer CFBundleVersion")
        require(matches(OS_VERSION, min_os) and all(part <= 255 for part in version_key(min_os)[1:]),
                "Invalid MinimumOSVersion")
        executable = info.get("CFBundleExecutable")
        require(matches(r"[A-Za-z0-9_-]+", executable) and root + executable in names,
                "Missing app executable")
        require(0 < archive.getinfo(root + executable).file_size <= MAX_IPA, "Invalid executable size")
        entitlements = inspect_executable(archive.read(root + executable), min_os)
    privacy = {key: info[key] for key in sorted(info) if re.fullmatch(r"NS.+UsageDescription(?:~\w+)?", key)}
    require(all(isinstance(value, str) and value.strip() for value in privacy.values()),
            "Invalid privacy usage description")
    return {"buildVersion": build, "buildNumber": build, "minOSVersion": min_os}, {
        "entitlements": entitlements,
        "privacy": privacy,
    }


def make_catalog(versions, permissions):
    return {
        "name": "WarpScout-X",
        "identifier": SOURCE,
        "sourceURL": BASE + "apps.json",
        "website": BASE,
        "description": "Official releases of WarpScout-X for iOS.",
        "iconURL": ICON,
        "featuredApps": [BUNDLE],
        "apps": [{
            "name": "WarpScout-X",
            "bundleIdentifier": BUNDLE,
            "developerName": "WarpScout-X contributors",
            "subtitle": "Test Cloudflare WARP endpoints",
            "localizedDescription": (
                "Check IPv4 Cloudflare WARP endpoints with AmneziaWG, measure connection quality, "
                "and export profiles for compatible VPN clients."
            ),
            "category": "utilities",
            "iconURL": ICON,
            "screenshots": SCREENSHOTS,
            "screenshotURLs": [image["imageURL"] for image in SCREENSHOTS],
            "appPermissions": permissions,
            "versions": versions,
        }],
    }


def validate_versions(versions):
    require(isinstance(versions, list) and versions, "Catalog must contain at least one version")
    previous = None
    for version in versions:
        require(isinstance(version, dict), "Invalid catalog version object")
        number = version.get("version")
        require(matches(VERSION, number), "Invalid catalog app version")
        build = version.get("buildVersion")
        require(matches(BUILD, build) and build == version.get("buildNumber"), f"{number}: invalid build number")
        current = version_key(number), int(build)
        require(previous is None or (current[0] < previous[0] and current[1] < previous[1]),
                f"{number}: versions and builds must be unique and strictly descending")
        previous = current
        require(version.get("downloadURL") == ipa_url(number), f"{number}: invalid download URL")
        size = version.get("size")
        require(type(size) is int and 0 < size <= MAX_IPA, f"{number}: invalid IPA size")
        require(matches(SHA256, version.get("sha256")), f"{number}: invalid SHA-256")
        require(matches(OS_VERSION, version.get("minOSVersion")), f"{number}: invalid minimum iOS")
        check_date(version.get("date"))
        notes = version.get("localizedDescription")
        require(isinstance(notes, str) and notes.strip(), f"{number}: missing release notes")


def read_catalog(path):
    catalog = json.loads(path.read_bytes())
    require(isinstance(catalog, dict) and catalog.get("identifier") == SOURCE and
            catalog.get("sourceURL") == BASE + "apps.json", "Invalid catalog identity")
    apps = catalog.get("apps")
    require(isinstance(apps, list) and len(apps) == 1 and isinstance(apps[0], dict) and
            apps[0].get("bundleIdentifier") == BUNDLE, "Invalid catalog app")
    app = apps[0]
    versions, permissions = app.get("versions"), app.get("appPermissions")
    validate_versions(versions)
    require(isinstance(permissions, dict) and set(permissions) == {"entitlements", "privacy"},
            "Invalid catalog permissions")
    entitlements, privacy = permissions["entitlements"], permissions["privacy"]
    require(isinstance(entitlements, list) and all(isinstance(key, str) and key for key in entitlements) and
            isinstance(privacy, dict) and all(isinstance(value, str) and value.strip() for value in privacy.values()),
            "Invalid catalog permissions")
    return catalog, versions, permissions


def update(path, downloads_path=None):
    _, versions, permissions = read_catalog(path) if path.exists() else (None, [], None)
    history = {version["version"]: version for version in versions}
    seen = set()
    newest_release = None
    newest_version = None
    for release in releases():
        metadata = release_metadata(release)
        if metadata is None:
            continue
        entry, api_digest = metadata
        number = entry["version"]
        if newest_version is None or version_key(number) > newest_version:
            newest_version = version_key(number)
            newest_release = release
        require(number not in seen, f"v{number}: duplicate release")
        seen.add(number)
        old = history.get(number)
        if old is not None:
            # Release notes can be edited. Keep the notes snapshot already published.
            require(all(old[key] == entry[key] for key in ("date", "downloadURL", "size")),
                    f"v{number}: release metadata conflicts with catalog history")
            if api_digest is not None:
                require(api_digest == "sha256:" + old["sha256"], f"v{number}: GitHub digest conflicts with history")
                continue
        with tempfile.TemporaryFile() as ipa:
            print(f"Verifying v{number} IPA")
            checksum = download(entry["downloadURL"], entry["size"], ipa)
            require(api_digest is None or api_digest == "sha256:" + checksum,
                    f"v{number}: downloaded IPA does not match GitHub SHA-256")
            require(old is None or old["sha256"] == checksum, f"v{number}: IPA conflicts with catalog history")
            if old is not None:
                continue
            fields, declared_permissions = inspect_ipa(ipa, number)
        require(permissions is None or permissions == declared_permissions,
                f"v{number}: permissions changed and require a catalog review")
        permissions = declared_permissions
        history[number] = entry | fields | {"sha256": checksum}
    for number in sorted(history.keys() - seen, key=version_key):
        print(f"Warning: v{number} is absent from the Releases API. Keeping its historical entry.", file=sys.stderr)
    versions = sorted(history.values(), key=lambda entry: version_key(entry["version"]), reverse=True)
    validate_versions(versions)
    if downloads_path is not None:
        if newest_version == version_key(versions[0]["version"]):
            downloads = make_downloads(versions[0], newest_release)
        else:
            downloads = json.loads(downloads_path.read_text(encoding="utf-8"))
            validate_downloads(downloads, versions[0])
        write_json(downloads_path, downloads)

    catalog = make_catalog(versions, permissions)
    if write_json(path, catalog, read_catalog):
        print(f"Catalog updated with {len(versions)} version(s)")
    else:
        print("Catalog is unchanged")


def write_json(path, document, validate=None):
    content = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists() and path.read_bytes() == content:
        return False
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as target:
        temp_path = Path(target.name)
        try:
            target.write(content)
            target.close()
            temp_path.chmod(0o644)
            if validate is not None:
                validate(temp_path)
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate the committed catalog without network access")
    args = parser.parse_args()
    path = ROOT / "apps.json"
    downloads_path = ROOT / "downloads.json"
    try:
        if args.check:
            catalog, versions, permissions = read_catalog(path)
            require(catalog == make_catalog(versions, permissions), "Unexpected catalog structure or metadata")
            validate_downloads(json.loads(downloads_path.read_text(encoding="utf-8")), versions[0])
            for url in [ICON, *(image["imageURL"] for image in SCREENSHOTS)]:
                require((ROOT / url.removeprefix(BASE)).is_file(), "Missing catalog image")
            print("Catalog and image paths validated")
        else:
            update(path, downloads_path)
    except HTTPError as error:
        print(f"Update failed: GitHub HTTP {error.code}. Check GitHub status and API rate limits.", file=sys.stderr)
        error.close()
        return 1
    except (URLError, TimeoutError):
        print("Update failed: GitHub connection failed or timed out.", file=sys.stderr)
        return 1
    except CatalogError as error:
        print(f"Update failed: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, OverflowError, EOFError, zipfile.BadZipFile, RuntimeError,
            struct.error, plistlib.InvalidFileException, ExpatError, zlib.error, http.client.HTTPException) as error:
        print(f"Update failed: invalid release data, IPA, or catalog I/O ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
