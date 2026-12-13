"""
Generate TypeScript interfaces for the API from the DRF serializers.

    python manage.py generate_api_types            # writes frontend/lib/api/generated-types.ts
    python manage.py generate_api_types --check    # exit 1 if the file is out of date

Every serializer class defined in a project app's serializers module becomes
`export interface <ClassName>` with the fields it returns (write-only fields
are skipped). SerializerMethodFields default to `ApiScalar`; known non-scalar
ones are listed in METHOD_FIELD_TYPES.
"""

import importlib
import inspect
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from rest_framework import serializers as drf

OUTPUT = Path(settings.BASE_DIR).parent / "frontend" / "lib" / "api" / "generated-types.ts"

# Exact types for fields the generator cannot infer (method fields, model
# properties, JSON fields, nullable sources). Keyed by (serializer, field).
METHOD_FIELD_TYPES = {
    ("CompanyProfileChangeSerializer", "changes"): "Record<string, ApiScalar>",
    ("CompanyProfileChangeSerializer", "previous"): "Record<string, ApiScalar>",
    ("CompanyProfileChangeSerializer", "needs_role"): '"board" | "admin" | null',
    ("CompanyProfileChangeSerializer", "decided_by_email"): "string | null",
    ("UserSerializer", "is_locked"): "boolean",
    ("ProductionDetailSerializer", "header"): "Record<string, ApiScalar>",
    ("ProductionRequestSerializer", "allocated_quantity"): "number",
    ("ProductionRequestSerializer", "remaining_quantity"): "number",
    ("ProductionRequestSerializer", "is_locked"): "boolean",
    ("ProductionRequestSerializer", "has_job_cards"): "boolean",
    ("ProductionRequestSerializer", "total_job_cards"): "number",
    ("ProductionRequestSerializer", "completed_job_cards"): "number",
    ("ProductionRequestSerializer", "running_job_cards"): "number",
    ("ProductionRequestSerializer", "pending_job_cards"): "number",
    ("ProductionRequestSerializer", "customer_name"): "string | null",
    ("ProductionRequestSerializer", "order_number"): "string | null",
    ("ProductionRequestSerializer", "product_name"): "string | null",
    ("ProductionListSerializer", "order_number"): "string | null",
    ("ProductionListSerializer", "customer_name"): "string | null",
    ("ProductionListSerializer", "sr_number"): "string | null",
    ("ProductionListSerializer", "accepted_quantity"): "number",
    ("ProductionListSerializer", "rejected_quantity"): "number",
    ("ProductionListSerializer", "produced_quantity"): "number",
    ("ProductionListSerializer", "remaining_quantity"): "number",
    ("ProductionListSerializer", "completion_percentage"): "number",
    ("SalesOrderListSerializer", "remaining_days"): "number | null",
    ("InspectionCreateSerializer", "customer_name"): "string | null",
    ("InspectionCreateSerializer", "inspector_name"): "string | null",
    ("InspectionCreateSerializer", "order_number"): "string | null",
    ("InspectionCreateSerializer", "reference_number"): "string | null",
    ("InspectionCreateSerializer", "source_type"): "string | null",
    ("InspectionCreateSerializer", "packed_quantity"): "number",
    ("InspectionCreateSerializer", "remaining_to_pack"): "number",
    ("SalesOrderOverviewSerializer", "product_count"): "number",
    ("SalesOrderOverviewSerializer", "ordered_quantity"): "number",
    ("SalesOrderOverviewSerializer", "dispatched_quantity"): "number",
    ("SalesOrderOverviewSerializer", "completion_percentage"): "number",
    ("SalesOrderOverviewLineSerializer", "production_requested"): "number",
    ("SalesOrderOverviewLineSerializer", "produced_quantity"): "number",
    ("SalesOrderOverviewLineSerializer", "inspected_quantity"): "number",
    ("SalesOrderOverviewLineSerializer", "packed_quantity"): "number",
    ("SalesOrderOverviewLineSerializer", "cumulative_packed_quantity"): "number",
    ("SalesOrderOverviewLineSerializer", "available_packed_quantity"): "number",
    ("SalesOrderOverviewLineSerializer", "remaining_to_pack"): "number",
    ("SalesOrderOverviewLineSerializer", "dispatched_quantity"): "number",
    ("SalesOrderOverviewLineSerializer", "remaining_to_dispatch"): "number",
    ("SalesOrderOverviewLineSerializer", "batch_count"): "number",
    ("SalesOrderOverviewLineSerializer", "inspection_count"): "number",
    ("SalesOrderOverviewLineSerializer", "packet_count"): "number",
    ("SalesOrderOverviewLineSerializer", "dispatch_count"): "number",
    ("SalesOrderOverviewLineSerializer", "production_request_id"): "number | null",
    ("SalesOrderOverviewLineSerializer", "job_card_id"): "number | null",
    ("SalesOrderOverviewLineSerializer", "has_job_cards"): "boolean",
    ("SalesOrderOverviewLineSerializer", "workflow_state"): "string",
}


def _ts_for(field, owner):
    override = METHOD_FIELD_TYPES.get((owner, getattr(field, "field_name", None)))
    if override:
        return override
    if isinstance(field, drf.ListSerializer):
        return f"{_ts_for(field.child, owner)}[]"
    if isinstance(field, drf.Serializer):
        return type(field).__name__
    if isinstance(field, drf.ManyRelatedField):
        return f"{_ts_for(field.child_relation, owner)}[]"
    if isinstance(field, drf.SerializerMethodField):
        return METHOD_FIELD_TYPES.get((owner, field.field_name), "ApiScalar")
    if isinstance(field, (drf.BooleanField,)):
        return "boolean"
    if isinstance(field, (drf.IntegerField, drf.FloatField, drf.PrimaryKeyRelatedField)):
        return "number"
    if isinstance(field, drf.DecimalField):
        return "string"  # COERCE_DECIMAL_TO_STRING
    if isinstance(field, (drf.ListField,)):
        return f"{_ts_for(field.child, owner)}[]" if getattr(field, "child", None) else "unknown[]"
    if isinstance(field, (drf.JSONField, drf.DictField)):
        return "unknown"
    if isinstance(field, drf.ReadOnlyField):
        return METHOD_FIELD_TYPES.get((owner, field.field_name), "ApiScalar")
    # Char, Email, Choice, Date, DateTime, File, Image, Slug, URL, UUID, StringRelated...
    return "string"


def _nullable(field):
    return getattr(field, "allow_null", False) or isinstance(field, (drf.FileField, drf.ImageField))


def _serializer_classes():
    seen = {}
    for config in apps.get_app_configs():
        if not str(Path(config.path)).startswith(str(Path(settings.BASE_DIR))):
            continue
        try:
            module = importlib.import_module(f"{config.name}.serializers")
        except ModuleNotFoundError:
            continue
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if (
                cls.__module__ == module.__name__
                and issubclass(cls, drf.BaseSerializer)
                and name not in seen
                and name != "Serializer"
            ):
                seen[name] = cls
    return dict(sorted(seen.items()))


def build():
    lines = [
        "// GENERATED by `python manage.py generate_api_types` from the DRF serializers.",
        "// Do not edit by hand: change the serializer and re-run the command.",
        "",
        "export type ApiScalar = string | number | boolean | null",
        "",
    ]
    for name, cls in _serializer_classes().items():
        try:
            fields = cls().fields
        except Exception:  # serializers that need context or arguments
            continue
        readable = {n: f for n, f in fields.items() if not f.write_only}
        if not readable:
            continue  # input-only serializer (e.g. a password form): no response shape
        lines.append(f"export interface {name} {{")
        for field_name, field in readable.items():
            ts = _ts_for(field, name)
            if _nullable(field):
                ts += " | null"
            key = field_name if field_name.isidentifier() else f'"{field_name}"'
            lines.append(f"  {key}: {ts}")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


class Command(BaseCommand):
    help = "Generate frontend/lib/api/generated-types.ts from the DRF serializers."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="Fail if the file is out of date.")

    def handle(self, *args, check=False, **options):
        content = build()
        if check:
            current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
            # Line endings may differ after a Windows checkout; compare content only.
            if current.replace("\r\n", "\n") != content:
                raise CommandError(f"{OUTPUT} is out of date: run `python manage.py generate_api_types`.")
            self.stdout.write("API types are up to date.")
            return
        OUTPUT.write_text(content, encoding="utf-8", newline="\n")
        self.stdout.write(self.style.SUCCESS(f"Wrote {OUTPUT}"))
