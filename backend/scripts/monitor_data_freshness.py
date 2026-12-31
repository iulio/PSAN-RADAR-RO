#!/usr/bin/env python3
"""
Data Freshness Monitor for PSAN-RADAR-RO

Monitors the freshness of all data sources used by the system and alerts
when source data exceeds configured age thresholds.

Usage:
    python monitor_data_freshness.py [--stale-threshold-days DAYS] [--critical-threshold-days DAYS] [--warning-threshold-days DAYS] [--output-json] [--output-table] [--github-actions]
"""

import argparse
import json
import sys
from datetime import datetime, date
from pathlib import Path
from typing import Any
import tabulate


class DataFreshnessMonitor:
    """Monitor data source freshness across all manifests."""

    # Default thresholds in days
    DEFAULT_WARNING_DAYS = 365      # 1 year
    DEFAULT_STALE_DAYS = 730        # 2 years
    DEFAULT_CRITICAL_DAYS = 1095    # 3 years

    def __init__(
        self,
        sources_dir: Path,
        metadata_dir: Path,
        warning_days: int = DEFAULT_WARNING_DAYS,
        stale_days: int = DEFAULT_STALE_DAYS,
        critical_days: int = DEFAULT_CRITICAL_DAYS,
    ):
        self.sources_dir = sources_dir
        self.metadata_dir = metadata_dir
        self.warning_days = warning_days
        self.stale_days = stale_days
        self.critical_days = critical_days
        self.today = date.today()

    def find_manifest_files(self) -> list[Path]:
        """Find all manifest JSON files in sources directory (recursive)."""
        manifests = []
        for pattern in ("**/manifest*.json", "**/manifest.json"):
            manifests.extend(self.sources_dir.glob(pattern))
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for m in manifests:
            if m not in seen:
                seen.add(m)
                unique.append(m)
        return sorted(unique)

    def load_manifest(self, path: Path) -> dict[str, Any] | None:
        """Load and parse a manifest file."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            print(f"::warning file={path}::Failed to parse manifest: {e}", file=sys.stderr)
            return None

    def extract_reference_date(self, manifest: dict[str, Any], manifest_path: Path) -> date | None:
        """Extract reference_date from manifest. Handles nested structures (Eurostat)."""
        # Direct reference_date at root
        if "reference_date" in manifest:
            try:
                return datetime.strptime(manifest["reference_date"], "%Y-%m-%d").date()
            except ValueError:
                pass

        # Eurostat-style nested indicators
        if "indicators" in manifest:
            dates = []
            for indicator in manifest["indicators"].values():
                if "reference_date" in indicator:
                    try:
                        dates.append(datetime.strptime(indicator["reference_date"], "%Y-%m-%d").date())
                    except ValueError:
                        continue
            if dates:
                # Return the oldest (most conservative) date
                return min(dates)

        print(f"::warning file={manifest_path}::No valid reference_date found", file=sys.stderr)
        return None

    def get_dataset_name(self, manifest: dict[str, Any], manifest_path: Path) -> str:
        """Extract a human-readable dataset name from manifest."""
        if "dataset" in manifest:
            return manifest["dataset"]
        if "indicators" in manifest:
            return manifest.get("source_type", "Eurostat indicators")
        return manifest_path.stem

    def get_publisher(self, manifest: dict[str, Any]) -> str:
        """Extract publisher from manifest."""
        return manifest.get("publisher", "Unknown")

    def get_source_url(self, manifest: dict[str, Any]) -> str:
        """Extract source URL from manifest."""
        return manifest.get("source_url") or manifest.get("landing_page_url", "N/A")

    def calculate_age_days(self, ref_date: date) -> int:
        """Calculate age in days from reference date to today."""
        return (self.today - ref_date).days

    def classify_freshness(self, age_days: int) -> str:
        """Classify freshness based on age thresholds."""
        if age_days >= self.critical_days:
            return "CRITICAL"
        if age_days >= self.stale_days:
            return "STALE"
        if age_days >= self.warning_days:
            return "WARNING"
        return "FRESH"

    def get_freshness_color(self, status: str) -> str:
        """Get ANSI color code for freshness status."""
        colors = {
            "FRESH": "\033[92m",      # Green
            "WARNING": "\033[93m",    # Yellow
            "STALE": "\033[91m",      # Red
            "CRITICAL": "\033[95m",   # Magenta
            "RESET": "\033[0m",
        }
        return colors.get(status, "")

    def run(self) -> dict[str, Any]:
        """Run the freshness check and return report."""
        manifests = self.find_manifest_files()
        if not manifests:
            print("::warning::No manifest files found in sources directory", file=sys.stderr)
            return self._empty_report()

        results = []
        stale_or_critical = False

        for manifest_path in manifests:
            manifest = self.load_manifest(manifest_path)
            if not manifest:
                continue

            ref_date = self.extract_reference_date(manifest, manifest_path)
            if not ref_date:
                continue

            age_days = self.calculate_age_days(ref_date)
            status = self.classify_freshness(age_days)

            if status in ("STALE", "CRITICAL"):
                stale_or_critical = True

            result = {
                "source": str(manifest_path.relative_to(self.sources_dir)),
                "dataset": self.get_dataset_name(manifest, manifest_path),
                "publisher": self.get_publisher(manifest),
                "reference_date": ref_date.isoformat(),
                "age_days": age_days,
                "status": status,
                "source_url": self.get_source_url(manifest),
            }
            results.append(result)

        # Calculate overall freshness score
        freshness_score = self._calculate_freshness_score(results)

        # Generate recommendations
        recommendations = self._generate_recommendations(results)

        report = {
            "check_timestamp": datetime.now().isoformat(),
            "thresholds": {
                "warning_days": self.warning_days,
                "stale_days": self.stale_days,
                "critical_days": self.critical_days,
            },
            "sources": results,
            "summary": {
                "total_sources": len(results),
                "fresh": sum(1 for r in results if r["status"] == "FRESH"),
                "warning": sum(1 for r in results if r["status"] == "WARNING"),
                "stale": sum(1 for r in results if r["status"] == "STALE"),
                "critical": sum(1 for r in results if r["status"] == "CRITICAL"),
            },
            "freshness_score": freshness_score,
            "recommendations": recommendations,
            "has_stale_or_critical": stale_or_critical,
        }

        return report

    def _calculate_freshness_score(self, results: list[dict]) -> float:
        """Calculate overall freshness score (0-100)."""
        if not results:
            return 0.0

        # Weight: FRESH=100, WARNING=75, STALE=40, CRITICAL=10
        weights = {"FRESH": 100, "WARNING": 75, "STALE": 40, "CRITICAL": 10}
        total = sum(weights.get(r["status"], 0) for r in results)
        return round(total / len(results), 1)

    def _generate_recommendations(self, results: list[dict]) -> list[str]:
        """Generate update recommendations based on freshness status."""
        recommendations = []

        stale_sources = [r for r in results if r["status"] in ("STALE", "CRITICAL")]
        warning_sources = [r for r in results if r["status"] == "WARNING"]

        if stale_sources:
            for src in stale_sources:
                recommendations.append(
                    f"PRIORITY: Update '{src['dataset']}' (publisher: {src['publisher']}) - "
                    f"data from {src['reference_date']} is {src['age_days']} days old ({src['status']})"
                )

        if warning_sources:
            for src in warning_sources:
                recommendations.append(
                    f"MONITOR: '{src['dataset']}' (publisher: {src['publisher']}) - "
                    f"data from {src['reference_date']} is {src['age_days']} days old (WARNING)"
                )

        if not stale_sources and not warning_sources:
            recommendations.append("All data sources are fresh. No action required.")

        return recommendations

    def _empty_report(self) -> dict[str, Any]:
        """Return empty report structure."""
        return {
            "check_timestamp": datetime.now().isoformat(),
            "thresholds": {
                "warning_days": self.warning_days,
                "stale_days": self.stale_days,
                "critical_days": self.critical_days,
            },
            "sources": [],
            "summary": {"total_sources": 0, "fresh": 0, "warning": 0, "stale": 0, "critical": 0},
            "freshness_score": 0.0,
            "recommendations": ["No manifest files found"],
            "has_stale_or_critical": False,
        }

    def save_report(self, report: dict[str, Any]) -> None:
        """Save freshness report to metadata directory."""
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        report_path = self.metadata_dir / "freshness_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        print(f"Freshness report saved to: {report_path}")

    def print_table(self, report: dict[str, Any], use_color: bool = True) -> None:
        """Print human-readable table."""
        if not report["sources"]:
            print("No data sources found.")
            return

        headers = ["Source", "Dataset", "Publisher", "Reference Date", "Age (days)", "Status"]
        rows = []
        for src in report["sources"]:
            status = src["status"]
            if use_color:
                color = self.get_freshness_color(status)
                reset = "\033[0m"
                status_display = f"{color}{status}{reset}"
            else:
                status_display = status
            rows.append([
                src["source"],
                src["dataset"][:50] + ("..." if len(src["dataset"]) > 50 else ""),
                src["publisher"][:30] + ("..." if len(src["publisher"]) > 30 else ""),
                src["reference_date"],
                str(src["age_days"]),
                status_display,
            ])

        output_lines = []
        output_lines.append("\nData Freshness Report")
        output_lines.append("=" * 80)
        output_lines.append(tabulate.tabulate(rows, headers=headers, tablefmt="grid"))
        output_lines.append(f"\nSummary: {report['summary']}")
        output_lines.append(f"Freshness Score: {report['freshness_score']}/100")
        output_lines.append(f"Check Time: {report['check_timestamp']}")

        if report["recommendations"]:
            output_lines.append("\nRecommendations:")
            for rec in report["recommendations"]:
                output_lines.append(f"  - {rec}")

        # Write with UTF-8 encoding
        sys.stdout.buffer.write("\n".join(output_lines).encode("utf-8"))
        sys.stdout.buffer.write(b"\n")

    def print_github_actions_output(self, report: dict[str, Any]) -> None:
        """Print GitHub Actions annotations."""
        lines = []
        for src in report["sources"]:
            if src["status"] == "CRITICAL":
                lines.append(
                    f"::error file={src['source']}::"
                    f"Data source '{src['dataset']}' is CRITICAL: "
                    f"{src['age_days']} days old (reference: {src['reference_date']})"
                )
            elif src["status"] == "STALE":
                lines.append(
                    f"::error file={src['source']}::"
                    f"Data source '{src['dataset']}' is STALE: "
                    f"{src['age_days']} days old (reference: {src['reference_date']})"
                )
            elif src["status"] == "WARNING":
                lines.append(
                    f"::warning file={src['source']}::"
                    f"Data source '{src['dataset']}' is WARNING: "
                    f"{src['age_days']} days old (reference: {src['reference_date']})"
                )
        sys.stdout.buffer.write("\n".join(lines).encode("utf-8"))
        sys.stdout.buffer.write(b"\n")


def main():
    parser = argparse.ArgumentParser(
        description="Monitor data source freshness for PSAN-RADAR-RO",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python monitor_data_freshness.py
  python monitor_data_freshness.py --stale-threshold-days 730 --critical-threshold-days 1095
  python monitor_data_freshness.py --output-json --github-actions
  python monitor_data_freshness.py --output-table --no-color
        """,
    )
    parser.add_argument(
        "--sources-dir",
        type=Path,
        default=Path("backend/data/sources"),
        help="Directory containing manifest files (default: backend/data/sources)",
    )
    parser.add_argument(
        "--metadata-dir",
        type=Path,
        default=Path("backend/data/metadata"),
        help="Directory for output metadata (default: backend/data/metadata)",
    )
    parser.add_argument(
        "--warning-threshold-days",
        type=int,
        default=DataFreshnessMonitor.DEFAULT_WARNING_DAYS,
        help=f"Days after which data is WARNING (default: {DataFreshnessMonitor.DEFAULT_WARNING_DAYS})",
    )
    parser.add_argument(
        "--stale-threshold-days",
        type=int,
        default=DataFreshnessMonitor.DEFAULT_STALE_DAYS,
        help=f"Days after which data is STALE (default: {DataFreshnessMonitor.DEFAULT_STALE_DAYS})",
    )
    parser.add_argument(
        "--critical-threshold-days",
        type=int,
        default=DataFreshnessMonitor.DEFAULT_CRITICAL_DAYS,
        help=f"Days after which data is CRITICAL (default: {DataFreshnessMonitor.DEFAULT_CRITICAL_DAYS})",
    )
    parser.add_argument(
        "--output-json",
        action="store_true",
        help="Output full report as JSON to stdout",
    )
    parser.add_argument(
        "--output-table",
        action="store_true",
        help="Output human-readable table (default if no other output specified)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors in table output",
    )
    parser.add_argument(
        "--github-actions",
        action="store_true",
        help="Output GitHub Actions annotations (::warning::, ::error::)",
    )
    parser.add_argument(
        "--save-report",
        action="store_true",
        default=True,
        help="Save report to metadata directory (default: True)",
    )
    parser.add_argument(
        "--no-save-report",
        action="store_false",
        dest="save_report",
        help="Do not save report to metadata directory",
    )

    args = parser.parse_args()

    # Validate thresholds
    if not (args.warning_threshold_days < args.stale_threshold_days < args.critical_threshold_days):
        parser.error("Thresholds must satisfy: warning < stale < critical")

    # Default to table output if no explicit output requested
    if not args.output_json and not args.github_actions:
        args.output_table = True

    monitor = DataFreshnessMonitor(
        sources_dir=args.sources_dir,
        metadata_dir=args.metadata_dir,
        warning_days=args.warning_threshold_days,
        stale_days=args.stale_threshold_days,
        critical_days=args.critical_threshold_days,
    )

    report = monitor.run()

    if args.output_json:
        # Use sys.stdout.buffer for proper UTF-8 encoding on Windows
        sys.stdout.buffer.write(json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
        sys.stdout.buffer.write(b"\n")

    if args.output_table:
        monitor.print_table(report, use_color=not args.no_color)

    if args.github_actions:
        monitor.print_github_actions_output(report)

    if args.save_report:
        monitor.save_report(report)

    # Exit with non-zero if any source is STALE or CRITICAL
    if report["has_stale_or_critical"]:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()