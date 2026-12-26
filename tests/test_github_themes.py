"""Exercise the GitHub install paths offline, with no real boot files."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from test_all import ROOT, bundles, installer, setUpModule
from bootloom import artwork, cli, github


class GitHubInstallTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.urls = []
        self.slug = "sundial"
        self.design = f"themes/{self.slug}/appearance.conf"
        self.image = artwork.image(self.slug).relative_to(ROOT).as_posix()
        self.command = ["theme", "install", github.GALLERY + self.slug + "/", "--resolution", "4k",
                        "--conf", str(self.root / "theme.conf")]
        self.overrides = {}

    def response(self, request, timeout):
        path = request.full_url.removeprefix(github.RAW)
        self.urls.append(request.full_url)
        if path in self.overrides:
            return io.BytesIO(self.overrides[path])
        return io.BytesIO((ROOT / path).read_bytes())

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_studio_command_with_pre_upgrade_server(self):
        # Refreshing an old Studio process loads new JS but old theme metadata.
        script = (ROOT / "src/bootloom/studio.js").read_text(encoding="utf-8")
        start = script.index("function githubThemeCommand(")
        helper = script[start:script.index("\n}", start) + 2]
        old = dict(builtin=True, bootloader="grub", slug="aphelion",
                   install_command="./bootloom theme install aphelion")
        cases = [old, dict(old, github_command="server command"), dict(old, install_command=""),
                 dict(old, builtin=False), dict(old, slug="bad;command")]
        output = subprocess.check_output(
            ["node", "-e", helper + "\nconsole.log(JSON.stringify(" + json.dumps(cases) +
             ".map(githubThemeCommand)))"], text=True)
        self.assertEqual(json.loads(output), [github.install_command("aphelion"), "server command", "", "", ""])

    def test_url_fetches_only_the_requested_data_and_cleans_up(self):
        def check_install(cfg, opts, ask):
            wall = Path(cfg.wallpaper)
            self.assertEqual(wall.read_bytes(), (ROOT / self.image).read_bytes())
            self.assertNotEqual(wall, ROOT / self.image)
            self.assertEqual(cfg.title, "GitHub variant")
            self.assertEqual(cfg.size(), (3840, 2160))
            self.assertEqual((cfg.bootloader, opts["bootloader"]), ("grub", "grub"))
            self.assertFalse(opts["dry_run"] or cfg.write_timeout or cfg.write_default)

        self.overrides[self.design] = (ROOT / self.design).read_bytes().replace(b"SUNDIAL", b"GitHub variant")
        with patch("urllib.request.OpenerDirector.open", self.response), \
                patch.object(bundles, "repo_themes_dir", return_value=self.root / "empty"), \
                patch.object(artwork, "image", side_effect=AssertionError("used local wallpaper")), \
                patch.object(cli, "wizard") as wizard, patch.object(installer, "install", side_effect=check_install) as install, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(self.command + ["--yes"]), 0)
            self.assertEqual(self.urls, [github.RAW + name for name in
                                        ("themes/sundial/manifest.json", self.design, self.image)])
            wizard.assert_not_called()
            self.assertFalse(Path(install.call_args.args[0].wallpaper).parent.exists())
            self.assertFalse((self.root / "theme.conf").exists())
            with patch("builtins.input", return_value="n"):
                self.assertEqual(cli.main(self.command), 1)
            install.assert_called_once()

    def test_private_repository_uses_gh_with_fixed_repo_and_raw_content(self):
        def fake_gh(args, stdout, timeout):
            self.assertEqual(args, ["gh", "api", "--hostname", "github.com",
                                    "repos/r4gnir/bootloom/contents/" + self.image + "?ref=main",
                                    "-H", "Accept:application/vnd.github.raw+json"])
            stdout.write(b"image")
            return subprocess.CompletedProcess(args, 0)

        missing = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
        with patch("urllib.request.OpenerDirector.open", side_effect=missing), \
                patch("shutil.which", return_value="/usr/bin/gh"), patch("subprocess.run", side_effect=fake_gh):
            self.assertEqual(github._download(self.image, 5), b"image")
            with self.assertRaises(bundles.BundleError):
                github._download(self.image, 4)

    def test_bad_size_checksum_policy_or_url_never_reaches_installer(self):
        appearance = (ROOT / self.design).read_bytes()
        with patch("urllib.request.OpenerDirector.open", self.response), patch.object(installer, "install") as install, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for data in (b"x" * 65537, appearance + b"\n[boot]\ntimeout=1\n",
                         appearance.replace(b"builtin:sundial", b"/tmp/other.png"),
                         appearance.replace(b"font = inter", b"font = /tmp/font.ttf")):
                self.overrides[self.design] = data
                self.assertEqual(cli.main(self.command + ["--yes"]), 2)
            self.assertNotIn(github.RAW + self.image, self.urls)
            self.overrides = {self.image: b"corrupt PNG"}
            self.assertEqual(cli.main(self.command + ["--yes"]), 2)
            self.urls.clear()
            for slug in ("../../other", "sundial?ref=head", "sundial#x", "sundial%2Fother", "sundial/archive"):
                self.assertEqual(cli.main(["theme", "install", github.GALLERY + slug, "--yes"]), 2)
            self.assertFalse(self.urls)
            install.assert_not_called()

    @unittest.skipUnless(shutil.which("git"), "Git unavailable")
    def test_bootstrap_partial_download_excludes_unselected_blobs(self):
        # A file:// origin exercises actual git-upload-pack filtering without network access.
        origin = self.root / "origin"
        origin.mkdir()
        def git(*args):
            return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=origin)
        git("init", "-q", "-b", "main", "--template=")
        git("config", "uploadpack.allowFilter", "true")
        git("config", "uploadpack.allowAnySHA1InWant", "true")
        wanted = ["src/bootloom/cli.py", "helpers/bootloom-patch", "LICENSE", "THIRD_PARTY.md",
                  "artwork/MANIFEST.tsv", "artwork/LICENSE", "fonts/MANIFEST.tsv", "iconpacks/MANIFEST.tsv",
                  "themes/sundial/manifest.json", self.design, self.image, "fonts/inter/Regular.ttf",
                  "fonts/space-mono/Bold.ttf"]
        omitted = ["themes/sundial/preview.png", "themes/faultline/appearance.conf", "artwork/other.png",
                   "fonts/ubuntu/Bold.ttf", "iconpacks/whitesur/linux.png"]
        for filename in wanted + omitted:
            target = origin / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(filename)
        git("add", ".")
        git("-c", "user.name=Bootloom", "-c", "user.email=tests@example.invalid", "commit", "-qm", "fixture")
        bootstrap = runpy.run_path(str(ROOT / "get.py"))
        runtime = self.root / "runtime"
        runtime.mkdir()
        fetch = bootstrap["fetch_runtime"]
        with patch.dict(fetch.__globals__, REPOSITORY=origin.as_uri()):
            fetch(runtime, "sundial")
            bootstrap["fetch_assets"](runtime, github.asset_paths("sundial"))
        self.assertTrue(all((runtime / path).is_file() for path in wanted))
        self.assertFalse(any((runtime / path).exists() for path in omitted))
        missing = subprocess.check_output(["git", "rev-list", "--objects", "--missing=print", "HEAD"], cwd=runtime)
        for filename in omitted:
            self.assertIn(b"?" + git("rev-parse", "HEAD:" + filename).strip(), missing)
