import subprocess
import sys
import webbrowser
from dataclasses import asdict
from pathlib import Path

from omadisk.theme import Theme


class ReportTheme:
    """Dark CSS for the test report, drawn from the Omarchy theme."""

    @staticmethod
    def stylesheet(theme: Theme) -> str:
        variables = "\n".join(
            f"\t--{name}: {value};"
            for name, value in asdict(theme).items()
            if isinstance(value, str) and value.startswith("#")
        )
        body = Path(__file__).with_name("style.css").read_text()
        return f":root {{\n{variables}\n}}\n{body}"


class TestCommand:
    """Runs the test suite and opens the HTML report."""

    @staticmethod
    def run() -> int:
        report = Path.cwd() / "results.html"
        style = Path.cwd() / "results-theme.css"
        style.write_text(ReportTheme.stylesheet(Theme.load()))
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                f"--html={report}",
                "--self-contained-html",
                f"--css={style}",
            ],
            check=False,
        )
        if report.exists():
            webbrowser.open(report.as_uri())
        else:
            print(
                "No report written. Is pytest installed? Try: uv sync --dev",
                file=sys.stderr,
            )
        return result.returncode
