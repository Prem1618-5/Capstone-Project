"""Command line entry point.

    fairvalue download                    # fetch all official sources (~2.5 GB)
    fairvalue synthetic                   # write the offline synthetic dataset
    fairvalue run --config base           # full pipeline -> reports/ and artifacts/
    fairvalue export --config base        # production model + artifacts only (reuses saved evaluation)
    fairvalue ablate --config base        # ablation study -> reports/ablation_report.md
    fairvalue stress --config base        # rate-shock stress test -> reports/stress_test.md
    fairvalue benchmark --config base     # open benchmark table (sector-level, no addresses)
    fairvalue all --config synthetic      # synthetic data + run + ablate (CI / demo)
"""

from __future__ import annotations

import argparse
import logging
import sys

from fairvalue.config import load_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fairvalue", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "synthetic", "run", "export", "ablate", "stress", "benchmark", "all"])
    parser.add_argument("--config", default="base", help="config name in configs/ or a YAML path")
    parser.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE",
                        help="dotted overrides, e.g. cleaning.outlier_rule=none")
    parser.add_argument("--only", default=None, help="ablate: comma-separated ablation keys, e.g. 1,2,M")
    parser.add_argument("--no-baselines", action="store_true")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    import yaml

    overrides = {k: yaml.safe_load(v) for k, v in (s.split("=", 1) for s in args.set)}
    cfg = load_config(args.config, overrides)

    if args.command in ("synthetic", "all") and cfg["mode"] == "synthetic":
        from fairvalue.data.synthetic import generate_synthetic

        generate_synthetic(cfg)
    if args.command == "download":
        from fairvalue.data.sources import download_all

        download_all(cfg)
    if args.command in ("run", "all"):
        from fairvalue.pipeline import run

        meta = run(cfg, baselines=not args.no_baselines, use_cache=not args.no_cache)
        m = meta["metrics"]
        print(f"Test MdAPE {m['mdape']:.1%} | within 10% {m['within_10']:.1%} | "
              f"80% coverage {m['coverage_80']:.1%} | 90% coverage {m['coverage_90']:.1%}")
    if args.command == "export":
        from fairvalue.pipeline import export_only

        meta = export_only(cfg)
        print(f"Artifacts written; serving month {meta['serving_month']}")
    if args.command in ("ablate", "all"):
        from fairvalue.evaluation.ablation import AblationRunner

        AblationRunner(cfg).run(only=args.only.split(",") if args.only else None)
    if args.command == "stress":
        from fairvalue.pipeline import stress_test

        stress_test(cfg)
    if args.command == "benchmark":
        from fairvalue.pipeline import export_benchmark, prepare

        export_benchmark(prepare(cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
