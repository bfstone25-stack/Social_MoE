"""
observability.py
----------------
OpenTelemetry-based tracing for SOCIAL-MoE.

This module provides a simple helper to create a tracer for any service
(component / agent / expert). With tracing enabled, you can:
- see end-to-end call chains across agents and experts,
- debug failures by following a trace ID through the system,
- measure latency and bottlenecks in a production cluster.
"""

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource

from config import SystemConfig


def setup_tracing(service_name: str):
    """
    Initialize OpenTelemetry tracing for a given logical service.

    Parameters
    ----------
    service_name : str
        A human-readable name for this component (e.g. "CodeExpert",
        "SocialAgent", "Gateway"). This will show up in Jaeger / Grafana.

    Returns
    -------
    tracer : opentelemetry.trace.Tracer
        A tracer object that can be used with `with tracer.start_as_current_span(...)`.
    """
    # 1. Describe who we are (service name etc.)
    resource = Resource(
        attributes={
            "service.name": service_name,
        }
    )

    # 2. Create a tracer provider (the factory that issues span “ID cards”)
    provider = TracerProvider(resource=resource)

    # 3. Configure an OTLP exporter to send spans to Jaeger / Grafana / etc.
    exporter = OTLPSpanExporter(
        endpoint=SystemConfig.OTEL_ENDPOINT,
        insecure=True,  # demo only; in production use TLS
    )

    # 4. Use batch export to avoid too many small network calls
    span_processor = BatchSpanProcessor(exporter)
    provider.add_span_processor(span_processor)

    # 5. Set this provider as the global one
    trace.set_tracer_provider(provider)

    return trace.get_tracer(service_name)


# A convenient default tracer for infrastructure code.
tracer = setup_tracing("social-moe-infrastructure")
