"""Exercise the GitHub install paths offline, with no real boot files."""
from contextlib import redirect_stderr, redirect_stdout
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

from test_all import ROOT, bundles, installer, setUpModule
from bootloom import artwork, cli, github


class GitHubInstallTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.sysroot = self.root / "sysroot"
        self.sysroot.mkdir()
        self.urls = []
        self.slug = "sundial"
        self.design = f"themes/{self.slug}/appearance.conf"
        self.image = artwork.image(self.slug).relative_to(ROOT).as_posix()
        self.command = ["theme", "install", github.GALLERY + self.slug + "/", "--resolution", "4k",
                        "--conf", str(self.root / "theme.conf"), "--root", str(self.sysroot)]
        self.overrides = {}

    def response(self, request, timeout):
        path = request.full_url.removeprefix(github.RAW)
        self.urls.append(request.full_url)
        if path in self.overrides:
            return io.BytesIO(self.overrides[path])
        return io.BytesIO((ROOT / path).read_bytes())

    def test_public_launcher_matches_gallery_digest(self):
        tool = runpy.run_path(str(ROOT / "tools/assemble_grub_installer.py"))
        version = github.GRUB_RELEASE.rsplit("/", 1)[1]
        hashes = (ROOT / "packaging" / (version + ".sha256")).read_text().splitlines()
        slugs = [p.parent.name for p in (ROOT / "themes").glob("*/appearance.conf")]
        self.assertCountEqual([line.split()[1] for line in hashes],
                              [f"{slug}-{size}.tar.gz" for slug in slugs for size in tool["SIZES"]])
        launcher = tool["assemble_pinned"](github.GRUB_RELEASE, hashes).encode()
        self.assertEqual(hashlib.sha256(launcher).hexdigest(), github.LAUNCHER_SHA256)
        for doc in ("README.md", "themes/README.md", "docs/CLI.md"):
            text = (ROOT / doc).read_text()
            self.assertIn(github.LAUNCHER_SHA256, text)
            self.assertIn(github.GRUB_RELEASE + "/get.sh", text)

    def test_setup_pins_its_source_and_the_immutable_installer(self):
        setup = (ROOT / "packaging/setup-grub.sh").read_bytes()
        self.assertEqual(hashlib.sha256(setup).hexdigest(), github.SETUP_SHA256)
        self.assertRegex(github.SETUP_COMMIT, r"^[a-f0-9]{40}$")
        self.assertIn("digest=" + github.LAUNCHER_SHA256, setup.decode())
        self.assertIn("url=" + github.GRUB_RELEASE + "/get.sh", setup.decode())
        self.assertIn(github.setup_command(), (ROOT / "themes/README.md").read_text())
        self.assertIn("const GRUB_SETUP = " + json.dumps(github.setup_command()) + ";",
                      (ROOT / "src/bootloom/studio.js").read_text())
        for name in ("../bad", "--yes", "test;touch", "bad name"):
            with self.assertRaises(ValueError):
                github.shortcut(name)
        subprocess.run(["sh", "-n", "packaging/setup-grub.sh"], cwd=ROOT, check=True)

    @unittest.skipIf(os.getuid() == 0, "Per-user setup requires an ordinary account")
    def test_user_setup_rechecks_installer_and_protects_existing_files(self):
        home = self.root / "test home"
        home.mkdir(mode=0o700)
        tool = runpy.run_path(str(ROOT / "tools/assemble_grub_installer.py"))
        version = github.GRUB_RELEASE.rsplit("/", 1)[1]
        hashes = (ROOT / "packaging" / (version + ".sha256")).read_text().splitlines()
        installer = self.root / "installer"
        installer.write_text(tool["assemble_pinned"](github.GRUB_RELEASE, hashes))
        fake = self.root / "curl"
        fake.write_text(f"""#!/bin/sh
for dest do :; done
case "$*" in
  *setup-grub.sh*) cp "$SETUP" "$dest" ;;
  *{version}/get.sh*) cp "$INSTALLER" "$dest" ;;
  *) exit 99 ;;
esac
""")
        fake.chmod(0o700)
        env = dict(HOME=str(home), PATH=f"{self.root}:/usr/bin:/bin",
                   SETUP=str(ROOT / "packaging/setup-grub.sh"), INSTALLER=str(installer))
        command = home / ".local/bin/bootloom-grub"
        payload = home / ".local/lib/bootloom-grub" / (version + ".sh")

        def run(cmd, error=None, **settings):
            result = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True,
                                    env={**env, **settings})
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        setup = github.setup_command()
        corrupt = self.root / "corrupt"
        corrupt.write_text('echo "should never run" > "$HOME/ran"\n')
        run(setup, "sha256sum", SETUP=str(corrupt))
        run(setup, "checksum mismatch", INSTALLER=str(corrupt))
        self.assertFalse(command.exists() or payload.exists() or (home / "ran").exists())
        command.symlink_to(corrupt)
        run(setup, "Refusing to overwrite")
        command.unlink()
        command.write_text("unrelated")
        command.chmod(0o700)
        run(setup, "differs")
        self.assertEqual(command.read_text(), "unrelated")
        command.unlink()
        # Authentic unmodified grub-v2 wrapper upgrades safely while preserving grub-v2.sh.
        v2_wrapper = (
            "#!/bin/sh\nset -eu\n"
            "digest=84ab07e7697d40af394b48ba1b9fa92908853487f9ded713724acdce5d06229b\n"
            "umask 077\n"
            "fail() { printf 'Bootloom: %s\\n' \"$*\" >&2; exit 1; }\n"
            "for tool in mktemp sha256sum cp rm; do\n"
            "    command -v \"$tool\" >/dev/null || fail \"Missing $tool. Install it and retry.\"\n"
            "done\n"
            "case ${HOME:-} in /*) ;; *) fail \"Set HOME to your absolute home directory.\" ;; esac\n"
            "src=$HOME/.local/lib/bootloom-grub/grub-v2.sh\n"
            "[ -f \"$src\" ] && [ ! -L \"$src\" ] || fail \"Missing or unsafe $src. Inspect it and run setup again.\"\n"
            "tmp=$(mktemp -d /tmp/bootloom-grub.XXXXXXXX) || fail \"Check permissions and free space in /tmp.\"\n"
            "trap 'rm -rf -- \"$tmp\"' EXIT\n"
            "trap 'exit 130' INT HUP TERM\n"
            "cp -- \"$src\" \"$tmp/get.sh\" || fail \"Cannot read $src. Check permissions and disk space.\"\n"
            "printf '%s  %s\\n' \"$digest\" \"$tmp/get.sh\" | sha256sum -c - >/dev/null ||\n"
            "    fail \"Installer checksum mismatch. Preserve the suspect file, move it aside and repeat trusted setup.\"\n"
            "/bin/sh \"$tmp/get.sh\" \"$@\"\n"
        )
        v2_payload = payload.parent / "grub-v2.sh"
        v2_payload.parent.mkdir(parents=True, exist_ok=True)
        v2_payload.write_text("old-v2-payload\n")
        v2_payload.chmod(0o600)
        command.write_text(v2_wrapper)
        command.chmod(0o700)
        self.assertIn("export PATH", run(setup))
        self.assertEqual(payload.read_bytes(), installer.read_bytes())
        self.assertEqual(v2_payload.read_text(), "old-v2-payload\n")
        self.assertEqual(command.stat().st_mode & 0o777, 0o700)
        env["PATH"] = f"{command.parent}:" + env["PATH"]
        self.assertIn("No boot files changed", run(setup))
        self.assertEqual(len(run("bootloom-grub list").splitlines()), 30)
        payload.write_bytes(corrupt.read_bytes())
        run("bootloom-grub list", "checksum mismatch")
        run(setup, "checksum mismatch")
        self.assertFalse((home / "ran").exists())
        self.assertFalse((home / ".profile").exists())

    def test_release_guardrails(self):
        import re
        from bootloom import __version__
        tag = github.GRUB_RELEASE.rsplit("/", 1)[1]
        major = __version__.split(".")[0]
        self.assertTrue(
            tag == f"grub-v{major}" or tag == f"v{__version__}",
            f"__version__={__version__!r} does not match release tag {tag!r}",
        )
        builder_src = (ROOT / "tools/build_grub_release.py").read_text(encoding="utf-8")
        self.assertNotIn("tree/grub-v2/", builder_src)
        js = (ROOT / "src/bootloom/studio.js").read_text(encoding="utf-8")
        self.assertIn(github.GRUB_RELEASE + "/get.sh", js)
        self.assertIn(github.LAUNCHER_SHA256, js)
        tpg = runpy.run_path(str(ROOT / "tools/test_prebuilt_grub.py"))
        system_tools = set(tpg["SYSTEM_TOOLS"])
        get_in = (ROOT / "packaging/get.sh.in").read_text(encoding="utf-8")
        m = re.search(r"for tool in ([^;]+); do", get_in)
        self.assertIsNotNone(m)
        checked_tools = set(m.group(1).split())
        self.assertIn("basename", checked_tools)
        self.assertTrue(checked_tools.issubset(system_tools), checked_tools - system_tools)
        forbidden = re.compile(r"(?:^|[|;&\s(`])(?:tail|head|cut|readlink|realpath|python3?)\b")
        for name in ("get.sh.in", "apply-grub.sh", "guard.sh", "recovery.sh"):
            lines = (ROOT / "packaging" / name).read_text(encoding="utf-8").splitlines()
            for lineno, line in enumerate(lines, 1):
                stripped = line.lstrip()
                if stripped.startswith("#") or "echo " in stripped or "fail " in stripped:
                    continue
                self.assertIsNone(forbidden.search(stripped), f"packaging/{name}:{lineno}: {line}")

    def test_launcher_rejects_failed_and_tampered_downloads(self):
        marker = self.root / "ran"
        payload = self.root / "script"
        payload.write_text('#!/bin/sh\necho "$@" > "$MARKER"\n')
        curl = self.root / "curl"
        curl.write_text('#!/bin/sh\nfor dest do :; done\ncp "$PAYLOAD" "$dest"\nexit "$STATUS"\n')
        curl.chmod(0o755)
        correct = hashlib.sha256(payload.read_bytes()).hexdigest()
        for digest, status, ok in [(correct, 22, False), ("a" * 64, 0, False), (correct, 0, True)]:
            with patch.object(github, "LAUNCHER_SHA256", digest):
                result = subprocess.run(["sh", "-c", github.install_command(self.slug) + " --dry-run"],
                                        env=dict(PATH=f"{self.root}:/usr/bin:/bin", MARKER=str(marker),
                                                 PAYLOAD=str(payload), STATUS=str(status)),
                                        capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            self.assertEqual(marker.exists(), ok)
        self.assertEqual(marker.read_text(), "sundial --dry-run\n")

    def test_saved_defaults_use_the_filesystem_backing_grub(self):
        mounts = self.root / "mounts"
        settings = self.root / "grub"
        snippets = self.root / "grub.d"
        snippets.mkdir()
        guard = (ROOT / "packaging/guard.sh").read_text().replace(
            "/proc/mounts", str(mounts)).replace("/etc/default/grub.d", str(snippets))
        check = 'fail() { echo "$*"; exit 1; }\nboot=/boot/grub\n' + guard + '\ncheck_saved_default "$1"'

        def verify(device, config, unsafe):
            settings.write_text(config + "\n")
            mounts.write_text("/dev/disk / btrfs rw 0 0\n" + device)
            result = subprocess.run(["sh", "-ec", check, "fixture", str(settings)], capture_output=True, text=True)
            self.assertEqual(result.returncode != 0, unsafe, result.stderr)
            if unsafe:
                self.assertIn("Unsafe saved GRUB default", result.stdout)

        for config in ('export GRUB_SAVEDEFAULT="true" # enabled', "GRUB_DEFAULT='saved'", "GRUB_SAVEDEFAULT=true;"):
            verify("", config, True)
            verify("/dev/mapper/volume /boot ext4 rw 0 0\n", config, True)
            verify("/dev/dm-1 /boot/grub ext4 rw 0 0\n", config, True)
            verify("/dev/disk2 /boot ext4 rw 0 0\n", config, False)
        verify("", "# GRUB_SAVEDEFAULT=true\nGRUB_DEFAULT=0 # GRUB_DEFAULT=saved", False)
        (snippets / "vendor.cfg").write_text('export GRUB_DEFAULT="saved"\n')
        verify("", "GRUB_DEFAULT=0", True)

    def test_prebuilt_release_launcher_is_self_contained(self):
        slugs = sorted(p.parent.name for p in (ROOT / "themes").glob("*/appearance.conf"))
        expected = []
        for slug in slugs:
            for size in ("720p", "1080p", "1440p", "4k"):
                name = f"{slug}-{size}.tar.gz"
                data = name.encode()
                (self.root / name).write_bytes(data)
                expected.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
        subprocess.run([sys.executable, str(ROOT / "tools/assemble_grub_installer.py"),
                        "--dir", str(self.root), "--github"], check=True, capture_output=True)
        script = self.root / "get.sh"
        source = script.read_text()
        self.assertIn("source_url='" + github.GRUB_RELEASE + "'", source)
        self.assertNotIn("file:///", source)
        self.assertNotIn("python", source.lower())
        self.assertCountEqual(expected, [line for line in source.splitlines() if line.endswith(".tar.gz")])
        subprocess.run(["sh", "-n", str(script)], check=True)
        listed = subprocess.check_output(["sh", str(script), "list"], text=True)
        self.assertEqual(listed.splitlines(), slugs)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_studio_command_with_pre_upgrade_server(self):
        # Refreshing an old Studio process loads new JS but old theme metadata.
        script = (ROOT / "src/bootloom/studio.js").read_text(encoding="utf-8")
        start = script.index("function githubThemeCommand(")
        helper = script[start:script.index("\n}", start) + 2]
        old = dict(builtin=True, bootloader="grub", slug="aphelion",
                   install_command="./bootloom theme install aphelion")
        expected = github.install_command("aphelion")
        cases = [old, dict(old, github_command="gh api repos/r4gnir/bootloom/contents/get.py"),
                 dict(old, github_command="curl old | python3 -I - aphelion"),
                 dict(old, github_command=expected), dict(old, install_command=""),
                 dict(old, builtin=False), dict(old, slug="bad;command")]
        output = subprocess.check_output(
            ["node", "-e", helper + "\nconsole.log(JSON.stringify(" + json.dumps(cases) +
             ".map(githubThemeCommand)))"], text=True)
        self.assertEqual(json.loads(output), [expected, expected, expected, expected, "", "", ""])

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

    def test_missing_file_fails_without_trying_github_cli(self):
        missing = urllib.error.HTTPError("url", 404, "Not Found", {}, io.BytesIO())
        self.addCleanup(missing.close)
        with patch("urllib.request.OpenerDirector.open", side_effect=missing), \
                patch("subprocess.run") as run:
            with self.assertRaisesRegex(bundles.BundleError, "404"):
                github._download(self.image, 5)
            run.assert_not_called()

    def test_download_enforces_size_limit(self):
        self.overrides[self.image] = b"image"
        with patch("urllib.request.OpenerDirector.open", self.response):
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


class StandaloneInstallerTests(unittest.TestCase):
    def setUp(self):
        self.launcher = runpy.run_path(str(ROOT / "get.py"))
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_published_indexes_are_current_and_scoped(self):
        builder = runpy.run_path(str(ROOT / "tools/index_installer.py"))
        expected = dict(builder["indexes"]())
        folder = ROOT / "installer"
        self.assertEqual(set(expected), {p.relative_to(folder).as_posix() for p in folder.rglob("*.json")})
        for name, data in expected.items():
            self.assertEqual(json.loads((folder / name).read_text()), data,
                             "Refresh checksums with python3 tools/index_installer.py")
        self.launcher["validate_files"](expected["runtime.json"], self.launcher["RUNTIME"])
        with patch.dict(self.launcher["theme_files"].__globals__, index=lambda path: expected[path + ".json"]):
            for path in sorted(folder.glob("themes/*.json")):
                slug = path.stem
                files = self.launcher["theme_files"](slug)
                self.assertEqual({p for p in files if p.startswith("themes/")},
                                 {f"themes/{slug}/manifest.json", f"themes/{slug}/appearance.conf"})
                self.assertEqual([p for p in files if p.startswith("artwork/")],
                                 [artwork.image(slug).relative_to(ROOT).as_posix()])
                self.assertFalse(any("preview" in name or ".git" in name for name in files))

    def test_only_sundial_files_are_requested_over_https(self):
        urls = []
        prefix = self.launcher["PREFIX"]

        class RawGitHub:
            def __init__(self, host, timeout):
                assert host == "raw.githubusercontent.com"

            def request(self, method, url, headers):
                assert method == "GET" and url.startswith(prefix)
                self.path = url.removeprefix(prefix)
                urls.append(self.path)

            def getresponse(self):
                response = io.BytesIO((ROOT / self.path).read_bytes())
                response.status = 200
                return response

            def close(self):
                pass

        with patch("http.client.HTTPSConnection", RawGitHub), patch("subprocess.run") as process:
            files = self.launcher["theme_files"]("sundial")
            self.launcher["fetch"](self.root, files)
            process.assert_not_called()
        self.assertCountEqual(urls, ["installer/themes/sundial.json", *files])
        self.assertEqual({p for p in files if p.endswith((".otf", ".ttf"))},
                         {"fonts/inter/Regular.otf", "fonts/space-mono/Bold.ttf"})
        self.assertFalse(any(p.startswith("iconpacks/") for p in files))
        for name in files:
            self.assertEqual((self.root / name).read_bytes(), (ROOT / name).read_bytes())

    def test_rejects_unexpected_paths_or_corrupted_files(self):
        error = self.launcher["DownloadError"]
        select = self.launcher["theme_files"]
        for path in ("../bad", "/etc/default/grub", "src/bootloom/cli.py", "themes/other/appearance.conf",
                     "themes/sundial/preview.png", "artwork/../sundial.png"):
            with patch.dict(select.__globals__, index=lambda _: {"files": {path: "0" * 64}}):
                with self.assertRaisesRegex(error, "Invalid GitHub file"):
                    select("sundial")
        fetch = self.launcher["fetch"]
        with patch.dict(fetch.__globals__, download=lambda *args: b"corrupt"):
            with self.assertRaisesRegex(error, "Checksum mismatch.*Retry"):
                fetch(self.root, {"LICENSE": "0" * 64})
        self.assertFalse((self.root / "LICENSE").exists())

    def test_http_failures_are_actionable(self):
        for status, message in [(404, "Unknown theme"), (302, "HTTP 302"), (429, "Wait"), (503, "retry")]:
            conn = MagicMock()
            conn.getresponse.return_value.__enter__.return_value.status = status
            with patch("time.sleep"), self.assertRaisesRegex(self.launcher["DownloadError"], message):
                self.launcher["download"](conn, "installer/themes/missing.json", 100)
        with patch("time.sleep"), self.assertRaisesRegex(self.launcher["DownloadError"], "DNS"):
            conn = MagicMock()
            conn.request.side_effect = TimeoutError("connection timed out")
            self.launcher["download"](conn, "installer/runtime.json", 100)

    def test_shell_reports_missing_python_curl_and_download_errors(self):
        env = dict(PATH=str(self.root))
        def check(message):
            result = subprocess.run(["/bin/sh", str(ROOT / "get.sh"), "sundial"],
                                    env=env, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

        check("sudo apt install python3")
        python = self.root / "python3"
        python.write_text("#!/bin/sh\nexit 1\n")
        python.chmod(0o755)
        check("Python 3.9")
        python.write_text("#!/bin/sh\nexit 0\n")
        check("Install curl")
        curl = self.root / "curl"
        curl.write_text("#!/bin/sh\necho partial; exit 22\n")
        curl.chmod(0o755)
        check("could not download the installer")

    def test_missing_grub_tools_and_sudo_explain_fixes(self):
        with patch("shutil.which", return_value=None), patch("http.client.HTTPSConnection") as connect:
            with self.assertRaisesRegex(ValueError, "grub-mkfont.*Install"):
                self.launcher["main"](["sundial"])
            connect.assert_not_called()
        args = cli.build_parser().parse_args(["theme", "install", "sundial"])
        with patch("os.geteuid", return_value=1000), patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "sudo is missing.*--dry-run"):
                self.launcher["check_tools"](args, "sundial", cli.distro)
        args.dry_run = True
        with patch.object(cli.distro, "read_os_release", return_value="ID=ubuntu"), \
                patch.object(cli.distro, "find_command", side_effect=["/usr/sbin/grub-mkconfig", None]):
            with self.assertRaisesRegex(ValueError, "grub-script-check.*apt install"):
                self.launcher["check_tools"](args, "sundial", cli.distro)

    def test_installation_errors_preserve_useful_context(self):
        failure = self.launcher["failure"]
        self.assertIn("free space", failure(OSError(errno.ENOSPC, "No space left")))
        self.assertIn("sudo -v", failure(subprocess.CalledProcessError(1, ["sudo", "-v"])))
        self.assertIn("Install", failure(FileNotFoundError(errno.ENOENT, "Missing command", "sync")))
        self.assertIn("mount", failure(OSError(errno.EROFS, "Read-only filesystem")))
        message = failure(installer.InstallError("inspect the rollback record"))
        self.assertIn("inspect the rollback record", message)
        self.assertIn("before rebooting", message)

    def test_shell_guard_checks_conflicts_and_last_theme(self):
        legacy = self.root / "etc/onepiece-grub"
        legacy.mkdir(parents=True)
        defaults = self.root / "etc/default/grub"
        defaults.parent.mkdir(parents=True, exist_ok=True)
        defaults.write_text("GRUB_DEFAULT=0\n")
        dropins = self.root / "etc/default/grub.d"
        dropins.mkdir(parents=True, exist_ok=True)
        grub_d = self.root / "etc/grub.d"
        grub_d.mkdir(parents=True, exist_ok=True)
        guard = (ROOT / "packaging/guard.sh").read_text()
        for host_p in (
            "/usr/local/sbin/onepiece-grub-patch",
            "/usr/local/bin/onepiece-grub-patch",
            "/etc/kernel/postinst.d/zzz-onepiece-patch",
            "/etc/kernel/postrm.d/zzz-onepiece-patch",
        ):
            guard = guard.replace(host_p, str(self.root / "absent" / host_p.lstrip("/")))
        # Use non-overlapping temp names so replacing /etc/default/grub never rewrites dropins.
        defaults_tmp = self.root / "mock_default_grub"
        defaults_tmp.write_text("GRUB_DEFAULT=0\n")
        dropins_tmp = self.root / "mock_grub_d_cfg"
        dropins_tmp.mkdir()
        legacy_tmp = self.root / "mock_onepiece"
        legacy_tmp.mkdir()
        grub_d_tmp = self.root / "mock_etc_grub_d"
        grub_d_tmp.mkdir()
        guard = (guard.replace("/etc/onepiece-grub", str(legacy_tmp))
                 .replace("/etc/default/grub.d", str(dropins_tmp))
                 .replace("/etc/default/grub", str(defaults_tmp))
                 .replace("/etc/grub.d", str(grub_d_tmp)))
        script = 'fail() { echo "$*"; exit 1; }\n' + guard + '\ncheck_conflicts\n'
        r1 = subprocess.run(["sh", "-ec", script], capture_output=True, text=True)
        self.assertNotEqual(r1.returncode, 0)
        self.assertIn("onepiece-grub", r1.stdout)
        legacy_tmp.rmdir()
        (dropins_tmp / "99-theme.cfg").write_text('GRUB_THEME="/boot/other/theme.txt"\n')
        r2 = subprocess.run(["sh", "-ec", script], capture_output=True, text=True)
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("GRUB_THEME", r2.stdout)
        (dropins_tmp / "99-theme.cfg").unlink()
        r3 = subprocess.run(["sh", "-ec", script], capture_output=True, text=True)
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        menu = self.root / "grub.cfg"
        menu.write_text(
            "set theme=($root)/boot/grub/themes/bootloom/theme.txt\n"
            "set theme=($root)/other/theme.txt\n"
            "/themes/bootloom/main.pf2\n/themes/bootloom/small.pf2\n/themes/bootloom/title.pf2\n"
        )
        t_script = 'fail() { echo "$*"; exit 1; }\n' + guard + f'\ncheck_theme_menu "{menu}"\n'
        r4 = subprocess.run(["sh", "-ec", t_script], capture_output=True, text=True)
        self.assertNotEqual(r4.returncode, 0)
        self.assertIn("final theme", r4.stdout)
        menu.write_text(
            "set theme=($root)/boot/grub/themes/bootloom/theme.txt\n"
            "menuentry \"Restart\" { reboot }\nmenuentry 'Restart' { reboot }\n"
            "/themes/bootloom/main.pf2\n/themes/bootloom/small.pf2\n/themes/bootloom/title.pf2\n"
        )
        r5 = subprocess.run(["sh", "-ec", t_script], capture_output=True, text=True)
        self.assertNotEqual(r5.returncode, 0)
        self.assertIn("Multiple Restart", r5.stdout)
