import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

INIT_SCRIPT = Path(__file__).resolve().parent.parent / "ponyup-init.sh"


def _extract_helpers():
    lines = INIT_SCRIPT.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("match_gnu_distro()"))
    end = next(i for i, line in enumerate(lines) if line.startswith("DEFAULT="))
    return "\n".join(lines[start:end])


HELPERS = _extract_helpers()


def _run_detect(
    tmpdir,
    *,
    lsb_script=None,
    etc_os_release=None,
    usr_os_release=None,
):
    root = Path(tmpdir)
    stub_bin = root / "bin"
    stub_bin.mkdir()

    # Keep only POSIX utilities needed by detect_gnu_distro so host lsb_release
    # cannot leak into tests where lsb_release is supposed to be absent.
    for tool in ("sed", "tail"):
        for candidate in ("/usr/bin/" + tool, "/bin/" + tool):
            if os.path.exists(candidate):
                os.symlink(candidate, stub_bin / tool)
                break

    if lsb_script is not None:
        lsb_path = stub_bin / "lsb_release"
        lsb_path.write_text("#!/bin/sh\n" + lsb_script + "\n")
        lsb_path.chmod(lsb_path.stat().st_mode | stat.S_IXUSR)

    primary = root / "etc-os-release"
    fallback = root / "usr-os-release"
    if etc_os_release is not None:
        primary.write_text(etc_os_release)
    if usr_os_release is not None:
        fallback.write_text(usr_os_release)

    script = (
        "set -o errexit\n"
        "set -o nounset\n"
        + HELPERS
        + "\n"
        + 'platform_triple_distro=""\n'
        + f'detect_gnu_distro "{primary}" "{fallback}"\n'
        + 'printf "%s" "${platform_triple_distro}"\n'
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={"PATH": str(stub_bin)},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


class TestGnuDistroDetection(unittest.TestCase):
    def test_init_script_invokes_detect_gnu_distro(self):
        text = INIT_SCRIPT.read_text()
        self.assertIn("detect_gnu_distro /etc/os-release /usr/lib/os-release", text)

    def test_lsb_release_supported_distros(self):
        cases = [
            ("Description:\tUbuntu 26.04 LTS", "ubuntu26.04"),
            ("Description:\tUbuntu 24.04.2 LTS", "ubuntu24.04"),
            ("Description:\tPop!_OS 24.04 LTS", "ubuntu24.04"),
            ("Description:\tDebian GNU/Linux 13 (trixie)", "debian13"),
            ("Description:\tDebian GNU/Linux 13", "debian13"),
            ("Description:\tDebian GNU/Linux 130 (future)", ""),
        ]
        for desc, expected in cases:
            with self.subTest(desc=desc), tempfile.TemporaryDirectory() as tmp:
                got = _run_detect(tmp, lsb_script=f'printf "%s\\n" "{desc}"')
                self.assertEqual(got, expected)

    def test_os_release_without_lsb_release(self):
        cases = [
            ('PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n', "debian13"),
            ('PRETTY_NAME="Debian GNU/Linux 13"\n', "debian13"),
            ("PRETTY_NAME='Debian GNU/Linux 13'\n", "debian13"),
            ("PRETTY_NAME=Debian GNU/Linux 13\n", "debian13"),
            ('PRETTY_NAME="Other OS"\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n', "debian13"),
            ('PRETTY_NAME="Debian GNU/Linux 130 (future)"\n', ""),
            ('PRETTY_NAME="Ubuntu 24.04.2 LTS"\n', "ubuntu24.04"),
            ('PRETTY_NAME="Ubuntu 26.04 LTS"\n', "ubuntu26.04"),
            ('ID=debian\nVERSION_ID="13"\n', ""),
        ]
        for content, expected in cases:
            with self.subTest(content=content), tempfile.TemporaryDirectory() as tmp:
                got = _run_detect(tmp, etc_os_release=content)
                self.assertEqual(got, expected)

    def test_usr_lib_os_release_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = _run_detect(tmp, usr_os_release='PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n')
            self.assertEqual(got, "debian13")

    def test_no_lsb_release_and_no_os_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = _run_detect(tmp)
            self.assertEqual(got, "")

    def test_failing_lsb_release_falls_back_to_os_release(self):
        cases = [
            "exit 1",
            'echo "error on stdout"; exit 1',
            'printf "Description:\\tn/a\\n"',
            'printf ""',
        ]
        for script in cases:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as tmp:
                got = _run_detect(
                    tmp,
                    lsb_script=script,
                    etc_os_release='PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n',
                )
                self.assertEqual(got, "debian13")


if __name__ == "__main__":
    unittest.main()
