#!/usr/bin/env python3
"""Pull the `spec` out of rendered PrometheusRule objects so promtool can check them."""
import sys

import yaml

docs = [d for d in yaml.safe_load_all(sys.stdin) if d and d.get("kind") == "PrometheusRule"]
groups = [g for d in docs for g in d["spec"]["groups"]]
yaml.safe_dump({"groups": groups}, sys.stdout, sort_keys=False)
