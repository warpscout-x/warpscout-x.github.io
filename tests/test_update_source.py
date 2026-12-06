import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import zipfile

spec = importlib.util.spec_from_file_location(
    "update_source", Path(__file__).resolve().parents[1] / "scripts" / "update-source.py"
)
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


class Response(io.BytesIO):
    def __init__(self, content, headers=None):
        super().__init__(content)
        self.headers = headers or {}


def ipa(version="1.0.0", build="1", min_os="17.0", bundle=source.BUNDLE,
        fmt=plistlib.FMT_XML, with_plist=True, extra=None):
    info = {
        "CFBundleIdentifier": bundle,
        "CFBundleShortVersionString": version,
        "CFBundleVersion": build,
        "MinimumOSVersion": min_os,
        "CFBundleExecutable": "WarpScout",
        "CFBundlePackageType": "APPL",
    }
    major, minor = map(int, min_os.split("."))
    header = struct.pack("<8I", 0xFEEDFACF, 0x0100000C, 0, 2, 1, 24, 0, 0)
    build_command = struct.pack("<6I", 0x32, 24, 2, (major << 16) | (minor << 8), 0, 0)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        if with_plist:
            archive.writestr("Payload/WarpScout.app/Info.plist", plistlib.dumps(info, fmt=fmt))
        archive.writestr("Payload/WarpScout.app/WarpScout", header + build_command)
        if extra:
            archive.writestr(extra, "")
    return stream.getvalue()


def release(content, version="1.0.0", **flags):
    return {
        "tag_name": "v" + version,
        "draft": False,
        "prerelease": False,
        "immutable": True,
        "published_at": "2026-12-05T13:34:22Z",
        "body": "Release notes.",
        "assets": [{
            "name": f"WarpScout-X-{version}.ipa",
            "state": "uploaded",
            "browser_download_url": source.ipa_url(version),
            "size": len(content),
            "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
        }],
    } | flags


class UpdateSourceTests(unittest.TestCase):
    def test_platform_downloads_follow_one_stable_release(self):
        version = {"version": "2.0.0"}
        assets = []
        for suffix in source.PLATFORM_SUFFIXES.values():
            url = source.ipa_url("2.0.0").removesuffix(".ipa") + suffix
            assets.append({"name": url.rsplit("/", 1)[1], "browser_download_url": url,
                           "state": "uploaded", "size": 123, "digest": "sha256:" + "a" * 64})
        downloads = source.make_downloads(version, {"assets": assets})
        self.assertEqual(downloads["assets"].keys(), source.PLATFORM_SUFFIXES.keys())
        self.assertEqual(downloads["version"], "2.0.0")
        incomplete = assets[:-1]
        with self.assertRaises(source.CatalogError):
            source.make_downloads(version, {"assets": incomplete})
        with self.assertRaises(source.CatalogError):
            source.validate_downloads(downloads, {"version": "2.0.1"})

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "apps.json"

    def update(self, releases, downloads=None):
        downloads = downloads or {}

        def respond(request, *, timeout):
            if request.full_url.startswith(source.API + "?"):
                return Response(json.dumps(releases).encode())
            return Response(downloads[request.full_url])

        with patch.object(source, "urlopen", side_effect=respond) as network:
            source.update(self.path)
        return network.call_count

    def versions(self):
        return json.loads(self.path.read_bytes())["apps"][0]["versions"]

    def test_correct_xml_and_binary_plists_sorted_by_numeric_version(self):
        first = ipa()
        second = ipa("1.10.0", "2", "18.0", fmt=plistlib.FMT_BINARY)
        self.update([release(first), release(second, "1.10.0")], {
            source.ipa_url("1.0.0"): first,
            source.ipa_url("1.10.0"): second,
        })
        versions = self.versions()
        self.assertEqual([entry["version"] for entry in versions], ["1.10.0", "1.0.0"])
        self.assertEqual([entry["minOSVersion"] for entry in versions], ["18.0", "17.0"])
        self.assertEqual(versions[0]["sha256"], hashlib.sha256(second).hexdigest())
        self.assertEqual(versions[0]["size"], len(second))
        self.assertEqual(versions[0]["buildVersion"], "2")
        self.assertEqual(versions[0]["buildNumber"], "2")

    def test_corrupted_ipa(self):
        with self.assertRaises(zipfile.BadZipFile):
            source.inspect_ipa(io.BytesIO(b"broken"), "1.0.0")

    def test_missing_info_plist(self):
        with self.assertRaisesRegex(source.CatalogError, "missing the app Info.plist"):
            source.inspect_ipa(io.BytesIO(ipa(with_plist=False)), "1.0.0")

    def test_incorrect_bundle(self):
        with self.assertRaisesRegex(source.CatalogError, "bundle identifier"):
            source.inspect_ipa(io.BytesIO(ipa(bundle="com.example.app")), "1.0.0")

    def test_tag_mismatch(self):
        with self.assertRaisesRegex(source.CatalogError, "tag and IPA version"):
            source.inspect_ipa(io.BytesIO(ipa()), "1.0.1")

    def test_unsafe_zip_path(self):
        with self.assertRaisesRegex(source.CatalogError, "unsafe ZIP path"):
            source.inspect_ipa(io.BytesIO(ipa(extra="Payload/../file")), "1.0.0")

    def test_wrong_digest(self):
        content = ipa()
        item = release(content)
        item["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(source.CatalogError, "does not match GitHub SHA-256"):
            self.update([item], {source.ipa_url("1.0.0"): content})

    def test_size_mismatch(self):
        content = ipa()
        for delta, reason in [(1, "smaller"), (-1, "larger")]:
            with self.subTest(delta=delta):
                item = release(content)
                item["assets"][0]["size"] += delta
                with self.assertRaisesRegex(source.CatalogError, reason):
                    self.update([item], {source.ipa_url("1.0.0"): content})

    def test_ambiguous_release(self):
        item = release(ipa())
        item["assets"].append({"name": "another.ipa"})
        with self.assertRaisesRegex(source.CatalogError, "exactly one IPA"):
            self.update([item])

    def test_skip_draft_and_prerelease(self):
        content = ipa()
        self.update(
            [release(content, "9.0.0", draft=True), release(content, "9.0.1", prerelease=True), release(content)],
            {source.ipa_url("1.0.0"): content},
        )
        self.assertEqual([entry["version"] for entry in self.versions()], ["1.0.0"])

    def test_keep_history_when_a_release_disappears(self):
        content = ipa()
        self.update([release(content)], {source.ipa_url("1.0.0"): content})
        original = self.versions()[0]
        second = ipa("1.0.1", "2")
        self.update([release(second, "1.0.1")], {source.ipa_url("1.0.1"): second})
        self.assertEqual(self.versions()[1], original)

    def test_repeat_without_download_or_write(self):
        content = ipa()
        item = release(content)
        self.update([item], {source.ipa_url("1.0.0"): content})
        original = self.path.read_bytes()
        modified = self.path.stat().st_mtime_ns
        self.assertEqual(self.update([item]), 1)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.path.stat().st_mtime_ns, modified)

    def test_missing_api_digest(self):
        content = ipa()
        item = release(content)
        del item["assets"][0]["digest"]
        self.assertEqual(self.update([item], {source.ipa_url("1.0.0"): content}), 2)
        self.assertEqual(self.versions()[0]["sha256"], hashlib.sha256(content).hexdigest())

    def test_same_version_conflict(self):
        content = ipa()
        item = release(content)
        self.update([item], {source.ipa_url("1.0.0"): content})
        duplicate = copy.deepcopy(item)
        duplicate["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(source.CatalogError, "conflicts with history"):
            self.update([duplicate])
        with self.assertRaisesRegex(source.CatalogError, "duplicate release"):
            self.update([item, item])

    def test_same_build_conflict(self):
        content, second = ipa(), ipa("1.0.1", "1")
        with self.assertRaisesRegex(source.CatalogError, "unique and strictly descending"):
            self.update([release(content), release(second, "1.0.1")], {
                source.ipa_url("1.0.0"): content, source.ipa_url("1.0.1"): second,
            })

    def test_mutable_release_is_rejected(self):
        with self.assertRaisesRegex(source.CatalogError, "immutable"):
            self.update([release(ipa(), immutable=False)])

    def test_network_and_rate_limit_errors_preserve_catalog(self):
        content = ipa()
        self.update([release(content)], {source.ipa_url("1.0.0"): content})
        original = self.path.read_bytes()
        rate_limit = HTTPError(source.API, 429, "rate limit", {}, io.BytesIO())
        self.addCleanup(rate_limit.close)
        errors = [URLError("timeout"), rate_limit]
        for error in errors:
            with self.subTest(error=type(error)), patch.object(source, "urlopen", side_effect=error):
                with self.assertRaises(type(error)):
                    source.update(self.path)
                self.assertEqual(self.path.read_bytes(), original)

    def test_invalid_api_response(self):
        with self.assertRaisesRegex(source.CatalogError, "JSON array"):
            self.update({"message": "unexpected"})
        with patch.object(source, "urlopen", return_value=Response(b"not JSON")):
            with self.assertRaises(json.JSONDecodeError):
                source.update(self.path)

    def test_api_pagination(self):
        link = f'<{source.API}?page=2&per_page=100>; rel="next"'
        with patch.object(source, "urlopen", side_effect=[
            Response(b'[{"tag_name":"v1.0.1"}]', {"Link": link}),
            Response(b'[{"tag_name":"v1.0.0"}]'),
        ]) as network:
            self.assertEqual([item["tag_name"] for item in source.releases()], ["v1.0.1", "v1.0.0"])
            self.assertEqual(network.call_args.args[0].full_url, source.API + "?page=2&per_page=100")

    def test_validation_failure_cannot_partially_update_catalog(self):
        first = ipa()
        self.update([release(first)], {source.ipa_url("1.0.0"): first})
        original = self.path.read_bytes()
        second, broken = ipa("1.0.1", "2"), b"broken"
        with self.assertRaises(zipfile.BadZipFile):
            self.update([release(second, "1.0.1"), release(broken, "1.0.2")], {
                source.ipa_url("1.0.1"): second,
                source.ipa_url("1.0.2"): broken,
            })
        self.assertEqual(self.path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
