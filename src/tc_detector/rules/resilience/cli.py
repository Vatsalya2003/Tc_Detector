"""`tc-rules-resilience`: run the resilience rules on a checkout, print candidates.

    uv run tc-rules-resilience --repo targets/spring-petclinic-microservices
    uv run tc-rules-resilience --repo targets/spring-petclinic-microservices \
        --pattern health-checks --out results/petclinic/resilience-candidates.jsonl

The repo name and commit come from targets.yaml, so candidates match the labels on a
subfolder target too. The held-out target needs --held-out.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tc_detector.rules.resilience import circuit_breaker, health_checks, saga
from tc_detector.targets import TARGETS_FILE, resolve_target

RULES = {
    circuit_breaker.PATTERN: circuit_breaker.detect,
    health_checks.PATTERN: health_checks.detect,
    saga.PATTERN: saga.detect,
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tc-rules-resilience")
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument(
        "--repo-name", help="default: from targets.yaml; required for a folder not listed there"
    )
    p.add_argument("--commit", help="default: the pin in targets.yaml, else the checkout's HEAD")
    p.add_argument(
        "--pattern", nargs="+", choices=sorted(RULES), help="run only these (default: all)"
    )
    p.add_argument("--held-out", action="store_true", help="allow the role: test target")
    p.add_argument("--targets", type=Path, default=TARGETS_FILE, help=argparse.SUPPRESS)
    p.add_argument("--out", type=Path, help="write candidates as JSON Lines here")
    args = p.parse_args(argv)

    try:
        repo_name, commit = resolve_target(
            args.repo,
            args.repo_name,
            args.commit,
            targets_file=args.targets,
            held_out=args.held_out,
        )
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    cands = [c for name in args.pattern or RULES for c in RULES[name](args.repo, repo_name, commit)]
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8") as f:
            for c in cands:
                f.write(c.to_json() + "\n")
    else:
        for c in cands:
            print(c.id, c.rule_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
