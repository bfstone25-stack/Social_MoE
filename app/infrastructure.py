"""app/infrastructure.py
--------------------------
Infrastructure helpers for Social MoE:

- OpenTelemetry-based tracing setup (Jaeger / OTLP).
- Ray cluster initialization (single-node or multi-node).

This module keeps low-level infrastructure concerns separate from
the core agent and workflow logic.
"""
import ray
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource

from app.config import SystemConfig


def setup_tracing(service_name: str):
    """Initialize distributed tracing for a given logical service.

    Parameters
    ----------
    service_name : str
        Short name of the component (e.g. "gateway", "infrastructure",
        "code-expert"). A prefix is automatically added from config.

    Returns
    -------
    tracer : opentelemetry.trace.Tracer
        Tracer object for creating spans.
    """
    full_name = f"{SystemConfig.observability.service_name_prefix}-{service_name}"

    resource = Resource(attributes={"service.name": full_name})
    provider = TracerProvider(resource=resource)

    exporter = OTLPSpanExporter(
        endpoint=SystemConfig.observability.otel_endpoint,
        insecure=True,  # demo; use TLS in production
    )

    span_processor = BatchSpanProcessor(exporter)
    provider.add_span_processor(span_processor)
    trace.set_tracer_provider(provider)

    return trace.get_tracer(full_name)


# Default tracer used by infrastructure-level components
tracer = setup_tracing("infrastructure")


def init_ray_cluster():
    """Initialize or connect to a Ray cluster.

    Uses the address and namespace from SystemConfig. This function
    is idempotent and safe to call multiple times.
    """
    if ray.is_initialized():
        return

    print(f"🔌 Connecting to Ray cluster at: {SystemConfig.ray.address} ...")
    try:
        ray.init(
            address=SystemConfig.ray.address,
            namespace=SystemConfig.ray.namespace,
            ignore_reinit_error=True,
        )
        print("✅ Ray successfully initialized.")
    except Exception as exc:
        print(f"⚠️ Failed to initialize Ray: {exc}")
        raise
