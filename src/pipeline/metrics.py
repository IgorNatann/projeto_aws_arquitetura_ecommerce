"""Metricas no CloudWatch via Embedded Metric Format (EMF).

Uma linha JSON no stdout vira metrica no CloudWatch sem chamada de API, sem
permissao extra e sem endpoint (vale mesmo para Lambdas na VPC).
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping

NAMESPACE = "EcomDataPlatform"


def emf_record(
    metrics: Mapping[str, float],
    dimensions: Mapping[str, str],
    namespace: str = NAMESPACE,
    unit: str = "Count",
) -> dict:
    return {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": namespace,
                    "Dimensions": [list(dimensions)],
                    "Metrics": [
                        {"Name": name, "Unit": "None" if name.endswith("Ratio") else unit}
                        for name in metrics
                    ],
                }
            ],
        },
        **dimensions,
        **metrics,
    }


def emit(metrics: Mapping[str, float], dimensions: Mapping[str, str], **kwargs) -> None:
    print(json.dumps(emf_record(metrics, dimensions, **kwargs)))
