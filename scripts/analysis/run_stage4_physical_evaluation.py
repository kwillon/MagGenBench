"""Run the existing full thermodynamics CLI against the isolated Stage 4 destination."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from mvpipeline.enrichment.standardized import sha256_file
from mvpipeline.magnetism.physical_batch import OUTPUT_DIR
from mvpipeline.thermodynamics.download import write_json
from mvpipeline.thermodynamics.full_run import CACHE_ONLY_ENV

STEPS = {
    "snapshot": ["snapshot"],
    "hull-a": ["hull-a"],
    "infer": ["infer", "--scope", "full", "--batch-size", "128"],
    "hull-b": ["hull-b"],
    "combine": ["combine"],
    "validate": ["validate"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-step", choices=STEPS)
    parser.add_argument("--through", choices=STEPS)
    parser.add_argument("--verify-reuse", action="store_true",
                        help="Replay hull-a, infer and hull-b and verify zero new calculations and identical CSV bytes")
    args = parser.parse_args()
    output = OUTPUT_DIR / "stage4"
    output.mkdir(parents=True, exist_ok=True)
    steps = list(STEPS)
    if args.verify_reuse and (args.from_step or args.through):
        parser.error("--verify-reuse selects its own boundaries")
    start, end = (steps.index("hull-a"), steps.index("hull-b")) if args.verify_reuse else (
        steps.index(args.from_step or "snapshot"), steps.index(args.through or "validate")
    )
    if end < start:
        parser.error("--through must follow --from-step")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    paths = [output / f"full_hull_mode_{mode}.csv" for mode in ("a", "b")]
    original = {path.name: sha256_file(path) for path in paths} if args.verify_reuse else None
    if args.verify_reuse:
        env[CACHE_ONLY_ENV] = "1"
        initial = output / "full_reference_inference_initial_summary.json"
        if not initial.exists():
            summary = (output / "full_reference_inference_summary.json").read_bytes()
            if json.loads(summary)["new_attempts"] == 0:
                raise RuntimeError("Cannot identify the original full inference summary")
            with initial.open("xb") as handle:
                handle.write(summary)
    replay_counts = {}
    with (output / "full_run.log").open("a", encoding="utf-8", buffering=1) as log:
        for step in steps[start:end + 1]:
            command = [sys.executable, "-m", "mvpipeline.thermodynamics.full_run",
                       "--output-dir", str(output), *STEPS[step]]
            step_env = env.copy()
            if step == "infer":
                runtime = OUTPUT_DIR / "chgnet_runtime"
                if runtime.is_dir():
                    step_env["PYTHONPATH"] = os.pathsep.join(filter(None, [
                        str(runtime.resolve()), env.get("PYTHONPATH"),
                    ]))
            print(f"Stage 4 {step}", flush=True)
            log.write(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')} {step}\n")
            before = time.monotonic()
            with subprocess.Popen(command, env=step_env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, encoding="utf-8", errors="replace") as job:
                for line in job.stdout:
                    log.write(line)
                    if args.verify_reuse and step in {"hull-a", "hull-b"}:
                        match = re.search(r"(\d+) new hull evaluations", line)
                        if match:
                            replay_counts[step] = int(match.group(1))
                    if "reference checkpoint:" not in line:
                        print(line, end="", flush=True)
                status = job.wait()
            record = {"step": step, "seconds": time.monotonic() - before, "exit_code": status}
            with (output / "pipeline_timings.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record) + "\n")
            if status:
                raise SystemExit(status)
    if args.verify_reuse:
        final = {path.name: sha256_file(path) for path in paths}
        inference = json.loads((output / "full_reference_inference_summary.json").read_bytes())
        if final != original or replay_counts != {"hull-a": 0, "hull-b": 0} or inference["new_attempts"] != 0:
            raise RuntimeError("Resume verification detected changed output or new calculations")
        write_json(output / "cache_reuse_validation.json", {
            "hull_csv_sha256": final, "new_hull_evaluations": replay_counts,
            "new_reference_inferences": inference["new_attempts"],
        })


if __name__ == "__main__":
    main()
