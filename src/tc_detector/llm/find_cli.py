"""`tc-find`: Experiment 2, send every scanned file to Claude and write candidates.

uv run tc-find --repo targets/spring-petclinic-microservices --patterns resilience --dry-run
uv run tc-find --repo targets/spring-petclinic-microservices --patterns resilience \
    --model claude-haiku-5-5 --group per-pattern --out results/petclinic/exp2/resilience.jsonl

Writes candidates as JSON Lines to --out (score them like rule output), and every finding
with Claude's evidence and confidence to <out>.findings.jsonl.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from tc_detector.llm.costlog import summarize
from tc_detector.llm.find import (
    FIND_PROMPTS,
    MAX_FILE_CHARS,
    FileJob,
    batches,
    estimate_tokens,
    file_block,
    find_in_file,
    find_target,
    finding_row,
    jobs,
    pattern_block,
    read_lines,
    select_patterns,
    to_candidates,
)
from tc_detector.llm.pricing import cost_usd
from tc_detector.llm.wrapper import DEFAULT_MODEL, SMALL_MODEL, Attributor, Settings


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="tc-find", description=__doc__.splitlines()[0])
    p.add_argument(
        "--repo",
        type=Path,
        required=True,
        help="the folder to scan (targets/<name>, plus its `path:` if targets.yaml has one)",
    )
    p.add_argument(
        "--repo-name",
        help="the repo name candidates get (default: read from targets.yaml; required for a "
        "folder that isn't a target there)",
    )
    p.add_argument(
        "--commit", help="the commit (default: the pin in targets.yaml, else the checkout's HEAD)"
    )
    p.add_argument("--targets", type=Path, default=Path("targets.yaml"), help=argparse.SUPPRESS)
    p.add_argument(
        "--held-out",
        action="store_true",
        help="allow a `role: test` target; it is scored once, so never use this while tuning",
    )
    p.add_argument(
        "--max-chars",
        type=int,
        default=MAX_FILE_CHARS,
        help=f"skip (and list) files bigger than this (default {MAX_FILE_CHARS:,})",
    )
    p.add_argument(
        "--patterns",
        required=True,
        help="an owner area (observability, contracts, resilience, abstraction), "
        "'all', or pattern names separated by commas",
    )
    p.add_argument(
        "--group",
        default="together",
        choices=["together", "per-pattern"],
        help="all chosen patterns in one call per file, or one call per pattern per file",
    )
    # Haiku by default: one call per file adds up, and dev runs should be cheap. Pass
    # --model claude-sonnet-5-5 for the Sonnet arm of a comparison.
    p.add_argument("--model", default=SMALL_MODEL)
    p.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--prompt-version", default="find-v1", choices=sorted(FIND_PROMPTS))
    p.add_argument("--limit", type=int, help="only the first N files (to try a few first)")
    p.add_argument("--out", type=Path, help="candidates file to write (JSON Lines)")
    p.add_argument(
        "--dry-run", action="store_true", help="count calls and estimate cost; no API call"
    )
    p.add_argument(
        "--show-prompt", action="store_true", help="with --dry-run, print the first request"
    )
    p.add_argument("--no-cache", action="store_true", help="always call the API, never store")
    p.add_argument(
        "--no-fallbacks", action="store_true", help="disable server-side refusal fallback"
    )
    p.add_argument("--cache-dir", type=Path, default=Path(".tc_cache"))
    p.add_argument("--cost-log", type=Path, default=Path("results/cost_log.jsonl"))
    args = p.parse_args(argv)
    if not args.dry_run and args.out is None:
        p.error("--out is required unless --dry-run")
    return args


def _dry_run(args: argparse.Namespace, todo: list[FileJob], texts: list[str], patterns) -> int:
    calls, tokens_in, tokens_out = estimate_tokens(texts, patterns, args.group)
    names = ", ".join(p.name for p in patterns)
    print(f"files: {len(todo)}  patterns: {names}  group: {args.group}  calls: {calls}")
    print(f"~input tokens: {tokens_in:,}  ~output tokens: {tokens_out:,} (rough, before caching)")
    for model in dict.fromkeys([args.model, SMALL_MODEL, DEFAULT_MODEL]):
        print(f"  {model}: ~${cost_usd(model, tokens_in, tokens_out):.2f}")
    if args.show_prompt and todo:
        prompt = FIND_PROMPTS[args.prompt_version]
        job, lines = todo[0], texts[0].splitlines()
        first = batches(patterns, args.group)[0]
        print(f"\n--- system [{prompt.version}]\n{prompt.system}")
        print(f"--- user block 1 (cached)\n{file_block(job.service, job.file, lines)}")
        print(f"--- user block 2\n{pattern_block(prompt, first)}")
    return 0


def resolve_target(args: argparse.Namespace) -> tuple[str, str | None]:
    """(repo name, commit) for the scanned folder. Raises ValueError with what to fix."""
    target = find_target(args.repo, args.targets)
    if target is None:
        if not args.repo_name:
            raise ValueError(
                f"{args.repo} is not a scanned folder in {args.targets}; pass --repo-name "
                "(and --commit) so candidates match the labels"
            )
        return args.repo_name, args.commit
    if args.repo_name and args.repo_name != target.name:
        raise ValueError(f"--repo-name {args.repo_name} but {args.targets} says {target.name}")
    if target.role == "test" and not args.held_out:
        raise ValueError(
            f"{target.name} is the held-out test set (scored once, never tuned on); "
            "pass --held-out only for the agreed held-out run"
        )
    commit = args.commit or target.commit
    head = subprocess.run(
        ["git", "-C", str(args.repo), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    if head and head != commit:
        raise ValueError(
            f"{args.repo} is checked out at {head[:12]}, but the run is for {commit[:12]}; "
            "run scripts/clone_targets.py so line numbers match the labels"
        )
    return target.name, commit


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        patterns = select_patterns(args.patterns)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    try:
        repo_name, commit = resolve_target(args)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    from tc_detector.scanner import scan

    inventory = scan(args.repo, repo_name=repo_name, commit=commit)
    todo = jobs(args.repo, inventory)[: args.limit]
    file_lines = {(j.service, j.file): read_lines(j.path) for j in todo}
    todo = [j for j in todo if file_lines[(j.service, j.file)]]  # empty files: nothing to find
    too_big = [j for j in todo if len("\n".join(file_lines[(j.service, j.file)])) > args.max_chars]
    if too_big:
        print(f"skipped {len(too_big)} file(s) over {args.max_chars:,} chars:", file=sys.stderr)
        for j in too_big:
            print(f"  {j.service}/{j.file}", file=sys.stderr)
        todo = [j for j in todo if j not in too_big]
    texts = ["\n".join(file_lines[(j.service, j.file)]) for j in todo]
    print(f"repo: {inventory.repo} @ {inventory.commit[:12]}", file=sys.stderr)

    if args.dry_run:
        return _dry_run(args, todo, texts, patterns)

    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
    import anthropic

    settings = Settings(
        model=args.model,
        effort=args.effort,
        fallbacks=not args.no_fallbacks,
        use_cache=not args.no_cache,
        cache_dir=args.cache_dir,
        cost_log=args.cost_log,
    )
    attributor = Attributor(settings)
    prompt = FIND_PROMPTS[args.prompt_version]
    findings, errors, dropped, spent = [], 0, 0, 0.0
    try:
        for n, job in enumerate(todo, start=1):
            lines = file_lines[(job.service, job.file)]
            for batch in batches(patterns, args.group):
                r = find_in_file(attributor, job, lines, batch, prompt)
                findings.extend(r.findings)
                dropped += r.dropped
                spent += r.call.cost_usd
                if r.call.error:
                    errors += 1
                    print(f"  {job.service}/{job.file}: {r.call.error}", file=sys.stderr)
            print(
                f"[{n}/{len(todo)}] {job.service}/{job.file}  findings so far: {len(findings)}"
                f"  ${spent:.4f}",
                file=sys.stderr,
            )
    except anthropic.AuthenticationError:
        print("Authentication failed: is ANTHROPIC_API_KEY set in .env?", file=sys.stderr)
        return 2

    candidates = to_candidates(findings, file_lines, inventory.repo, inventory.commit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(c.to_json() + "\n" for c in candidates), encoding="utf-8")
    log = args.out.with_suffix(".findings.jsonl")
    log.write_text(
        "".join(
            json.dumps(finding_row(f, prompt.version, args.group), ensure_ascii=False) + "\n"
            for f in findings
        ),
        encoding="utf-8",
    )
    print(
        f"{len(findings)} findings -> {len(candidates)} candidates in {args.out} "
        f"(findings with evidence: {log}); dropped {dropped}, failed calls {errors}, "
        f"spent ${spent:.4f}",
        file=sys.stderr,
    )
    if settings.cost_log and settings.cost_log.exists():
        t = summarize(settings.cost_log)
        print(f"[cost log {settings.cost_log}] total spent=${t['cost_usd']:.4f}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
