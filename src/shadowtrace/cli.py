"""Command-line interface for ShadowTrace.

Exit codes: 0 = scan completed, 2 = usage/policy error, 1 = unexpected error,
130 = interrupted by the user.
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import __version__
from .config import ConfigError, build_config
from .http_client import BudgetExceeded, PolicyError
from .pipeline import run_scan

EPILOG = """\
ethics & scope:
  ShadowTrace is an authorized security research tool. Only scan systems you
  own or have explicit written permission to test. All requests are read-only
  (GET/HEAD/OPTIONS), same-origin, rate-limited, and never modify the target.

scan types (nmap-style: pick one with -s/--scan; default is full):
  full     default pipeline: crawl + JS extraction + version variations +
           spec comparison + baseline learning + read-only verification
  quick    fast look: crawl depth 1, v1 variations only, 3 baseline probes
  deep     thorough: crawl depth 3, v1-v3 variations, 8 baseline probes
  passive  discovery only: crawl + extract + compare with the spec, sending
           NO baseline/verification requests (findings stay unverified)

  explicit tuning flags (--depth, --versions, --baseline-probes) override
  whatever the chosen scan type would use.

examples:
  # default scan of the team's own controlled test application
  shadowtrace http://127.0.0.1:5001 --local

  # quick scan
  shadowtrace http://127.0.0.1:5001 --local -s quick

  # authorized external scan (public IP verified; private ranges refused)
  shadowtrace https://api.example.com --i-am-authorized --delay 1.0

  # evaluate against known ground truth (detection rate / false positives)
  shadowtrace http://127.0.0.1:5001 --local \\
      --ground-truth test_app/ground_truth.json
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shadowtrace",
        description="Discover hidden and undocumented API endpoints "
                    "(authorized security research only).",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="target URL, e.g. http://127.0.0.1:5001")
    scan = parser.add_argument_group("scan type (nmap-style)")
    scan.add_argument("-s", "--scan", dest="scan",
                      choices=("full", "quick", "deep", "passive"),
                      default=None,
                      help="scan strategy: full (default), quick, deep, or "
                           "passive (no verification requests)")
    parser.add_argument("--depth", type=int, default=2,
                        help="crawl depth for same-origin pages (default: 2; "
                             "scan types set their own)")
    parser.add_argument("--delay", type=float, default=0.5,
                        help="politeness delay between requests in seconds "
                             "(default: 0.5)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="per-request timeout in seconds (default: 10)")
    parser.add_argument("--max-requests", type=int, default=500,
                        dest="max_requests",
                        help="scan-wide request budget (default: 500)")
    parser.add_argument("--versions", default="v1,v2",
                        help="comma-separated version tags for variations, "
                             "limited and capped (default: v1,v2)")
    parser.add_argument("--baseline-probes", type=int, default=5,
                        dest="baseline_probes",
                        help="random not-found probes (default: 5)")
    parser.add_argument("--output-dir", default="reports", dest="output_dir",
                        help="where to write report.json / report.md")
    parser.add_argument("--ground-truth", default="", dest="ground_truth",
                        help="optional JSON file of known endpoints for "
                             "detection-rate metrics")
    mode = parser.add_argument_group("safety gates")
    mode.add_argument("--local", action="store_true",
                      help="local testing mode: only localhost targets "
                           "(the team's own Flask test app)")
    mode.add_argument("--i-am-authorized", action="store_true",
                      dest="i_am_authorized",
                      help="confirm written authorization for external targets")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="verbose logging")
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns an exit code (does not raise SystemExit)."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        config = build_config(args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"ShadowTrace {__version__} — authorized security research only")
    print(f"  target: {config.target}")
    print(f"  scan  : {config.scan_profile} (verify={'on' if config.verify else 'off'})")
    print("  scope : same-origin, read-only (GET/HEAD/OPTIONS), rate-limited")

    try:
        run_scan(config)
    except PolicyError as exc:
        print(f"\nrefused by safety policy: {exc}", file=sys.stderr)
        return 2
    except BudgetExceeded as exc:
        print(f"\nscan stopped: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted by user.", file=sys.stderr)
        return 130
    except Exception as exc:  # last-resort guard: never dump a bare traceback
        logging.getLogger("shadowtrace.cli").exception("unexpected failure")
        print(f"\nerror: unexpected failure: {exc}", file=sys.stderr)
        return 1
    return 0
