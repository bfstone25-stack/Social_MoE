"""
OpenTelemetry tracing instrumentation for Social-MoE.
Provides distributed tracing across gateway, workers, and agents.
"""

from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.metrics import MeterProvider

try:
    from opentelemetry.exporter.jaeger.thrift import JaegerExporter
except ImportError:
    JaegerExporter = None

try:
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
except ImportError:
    FastAPIInstrumentor = None

try:
    from opentelemetry.instrumentation.grpc import GrpcInstrumentor
except ImportError:
    GrpcInstrumentor = None

try:
    from opentelemetry.instrumentation.redis import RedisInstrumentor
except ImportError:
    RedisInstrumentor = None

try:
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
except ImportError:
    SQLAlchemyInstrumentor = None

try:
    from opentelemetry.exporter.prometheus import PrometheusMetricReader
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
except ImportError:
    PrometheusMetricReader = None
    PeriodicExportingMetricReader = None
from common.config import get_config
from contextlib import contextmanager
import logging


logger = logging.getLogger(__name__)


def init_tracing(service_name: str):
    """Initialize Jaeger tracing for a service."""
    config = get_config()
    
    if not config.observability.enable_tracing:
        logger.info("Tracing disabled")
        return

    trace.set_tracer_provider(
        TracerProvider(resource=Resource.create({SERVICE_NAME: service_name}))
    )

    if JaegerExporter is not None:
        jaeger_exporter = JaegerExporter(
            agent_host_name=config.observability.jaeger_host,
            agent_port=config.observability.jaeger_port,
        )
        trace.get_tracer_provider().add_span_processor(BatchSpanProcessor(jaeger_exporter))

    if FastAPIInstrumentor:
        FastAPIInstrumentor().instrument()
    if GrpcInstrumentor:
        GrpcInstrumentor().instrument()
    if RedisInstrumentor:
        RedisInstrumentor().instrument()
    
    logger.info(f"Tracing initialized for {service_name}")


def init_metrics(service_name: str):
    """Initialize Prometheus metrics collection."""
    config = get_config()
    
    if not config.observability.enable_metrics:
        logger.info("Metrics disabled")
        return

    if PrometheusMetricReader is None:
        return
    prometheus_reader = PrometheusMetricReader()
    
    provider = MeterProvider(
        resource=Resource.create({SERVICE_NAME: service_name}),
        metric_readers=[prometheus_reader],
    )
    
    metrics.set_meter_provider(provider)
    logger.info(f"Metrics initialized for {service_name}")


class TelemetryContext:
    """Context for managing telemetry across request lifecycle."""

    def __init__(self, service_name: str, operation: str):
        self.service_name = service_name
        self.operation = operation
        self.tracer = trace.get_tracer(__name__)
        self.span = None

    def __enter__(self):
        self.span = self.tracer.start_span(self.operation)
        self.span.set_attribute("service", self.service_name)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.span.set_attribute("error", True)
            self.span.set_attribute("error_type", exc_type.__name__)
            self.span.set_attribute("error_message", str(exc_val))
        self.span.end()

    def add_event(self, name: str, attributes: dict = None):
        """Add an event to the span."""
        if self.span:
            self.span.add_event(name, attributes or {})

    def set_attribute(self, key: str, value):
        """Set an attribute on the span."""
        if self.span:
            self.span.set_attribute(key, value)


@contextmanager
def trace_operation(operation_name: str, attributes: dict = None):
    """Context manager for tracing individual operations."""
    tracer = trace.get_tracer(__name__)
    
    with tracer.start_as_current_span(operation_name) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        try:
            yield span
        except Exception as e:
            span.set_attribute("error", True)
            span.set_attribute("error_type", type(e).__name__)
            raise


def trace_expert_activation(expert_type: str, role: str, stage: str, modality: str):
    """Trace expert activation with context."""
    return trace_operation(
        f"expert_activation_{expert_type}",
        {
            "expert_type": expert_type,
            "role": role,
            "stage": stage,
            "modality": modality,
        }
    )


def trace_agent_communication(sender_id: str, receiver_id: str, message_type: str):
    """Trace agent-to-agent communication."""
    return trace_operation(
        f"agent_communication_{message_type}",
        {
            "sender": sender_id,
            "receiver": receiver_id,
            "message_type": message_type,
        }
    )


def trace_norm_enforcement(agent_id: str, norm_type: str, violation_count: int):
    """Trace norm enforcement events."""
    return trace_operation(
        f"norm_enforcement_{norm_type}",
        {
            "agent_id": agent_id,
            "norm_type": norm_type,
            "violation_count": violation_count,
        }
    )
