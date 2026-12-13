"""
Activity-log middleware (P2-B).

Records one ActivityLog entry for every successful write request to the API
(POST/PUT/PATCH/DELETE with a 2xx response): user, IP, module, the record's
readable reference, what changed (before -> after for detail routes) and the
submitted values. Configuration lives in activity_log/registry.py.

It never changes the outcome of a request: any failure while logging is
reported to the server log and swallowed.
"""

import logging
from decimal import Decimal

from activity_log import registry
from activity_log.utils import log_activity

logger = logging.getLogger(__name__)

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_DESCRIPTION = 1500
IGNORED_DIFF_FIELDS = {"updated_at", "created_at", "last_movement_at"}


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def _model_for(view_cls):
    queryset = getattr(view_cls, "queryset", None)
    if queryset is not None:
        return queryset.model
    serializer_class = getattr(view_cls, "serializer_class", None)
    meta = getattr(serializer_class, "Meta", None)
    return getattr(meta, "model", None)


def _own_label(obj):
    for field in registry.LABEL_FIELDS:
        value = getattr(obj, field, None)
        if value:
            return str(value)
    return None


def record_label(obj):
    """Readable reference for a record, e.g. 'SO-2026-00027'."""
    if obj is None:
        return None
    own = _own_label(obj)
    parent = None
    for relation in ("sales_order", "batch", "packet", "production", "purchase_order", "grn", "dispatch"):
        related = getattr(obj, relation, None) if hasattr(obj, relation) else None
        if related is not None and not isinstance(related, (str, int)):
            parent = _own_label(related)
            if parent:
                break
    stage = getattr(obj, "stage_name", None)
    if stage and parent:
        return f"{parent} / {stage}"
    if own and parent and type(obj).__name__ == "SalesOrderLine":
        return f"{parent} / {own}"
    if own:
        return own
    if parent:
        return f"{parent} (#{obj.pk})"
    return f"#{obj.pk}"


def _snapshot(obj):
    data = {}
    for field in obj._meta.concrete_fields:
        if field.name in IGNORED_DIFF_FIELDS:
            continue
        data[field.name] = getattr(obj, field.attname)
    return data


def _fmt(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, Decimal):
        value = value.normalize()
    text = str(value)
    return text if len(text) <= 80 else text[:77] + "..."


def _diff(before, after):
    changes = []
    for key, old in before.items():
        new = after.get(key)
        if old != new:
            label = key[:-3] if key.endswith("_id") else key
            changes.append(f"{label}: {_fmt(old)} → {_fmt(new)}")
    return changes


def _submitted(data):
    if not hasattr(data, "items"):
        return []
    parts = []
    for key, value in data.items():
        if any(word in key.lower() for word in registry.SENSITIVE_FIELDS):
            continue
        if isinstance(value, (list, tuple)):
            parts.append(f"{key}: {len(value)} item(s)")
        elif isinstance(value, dict):
            continue
        else:
            parts.append(f"{key}={_fmt(value)}")
    return parts


class ActivityLogMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        context = getattr(request, "_activity_context", None)
        if context is not None and 200 <= response.status_code < 300:
            try:
                self._write(request, response, context)
            except Exception:  # logging must never break the operation
                logger.exception("Activity log entry could not be written for %s", request.path)
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method not in WRITE_METHODS or not request.path.startswith("/api/"):
            return None
        view_cls = getattr(view_func, "cls", None)
        if view_cls is None or view_cls.__name__ in registry.SKIP_VIEWS:
            return None
        actions = getattr(view_func, "actions", None) or {}
        action = actions.get(request.method.lower(), request.method.lower())
        if (view_cls.__name__, action) in registry.SKIP_ACTIONS:
            return None

        context = {"view_cls": view_cls, "action": action, "pk": view_kwargs.get("pk")}
        model = _model_for(view_cls)
        context["model"] = model
        if model is not None and context["pk"] is not None:
            try:
                obj = model._default_manager.filter(pk=context["pk"]).first()
                if obj is not None:
                    context["label"] = record_label(obj)
                    context["before"] = _snapshot(obj)
            except Exception:
                logger.exception("Activity log could not read %s #%s", model.__name__, context["pk"])
        request._activity_context = context
        return None

    def _write(self, request, response, context):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return

        view_cls = context["view_cls"]
        action = context["action"]
        module, module_label = registry.MODULES.get(
            view_cls.__name__,
            (view_cls.__name__.replace("ViewSet", "").replace("View", ""), None),
        )
        module_label = module_label or module
        log_action, verb = registry.ACTIONS.get(action, ("STATUS_CHANGE", action.replace("_", " ")))

        model = context.get("model")
        pk = context.get("pk")
        data = getattr(response, "data", None)
        if pk is None and isinstance(data, dict) and data.get("id") is not None:
            pk = data.get("id")

        label = context.get("label")
        changes = []
        if model is not None and pk is not None and action != "destroy":
            obj = model._default_manager.filter(pk=pk).first()
            if obj is not None:
                label = record_label(obj)
                if context.get("before") is not None:
                    changes = _diff(context["before"], _snapshot(obj))

        drf_request = (getattr(response, "renderer_context", None) or {}).get("request")
        submitted = _submitted(getattr(drf_request, "data", None)) if drf_request is not None else []

        text = f"{module_label} {label or (f'#{pk}' if pk is not None else '')}".strip() + f": {verb}."
        if changes:
            text += " Changes: " + "; ".join(changes) + "."
        if submitted and (action == "create" or not changes):
            text += " Submitted: " + ", ".join(submitted) + "."
        if isinstance(data, dict) and isinstance(data.get("detail"), str) and action not in ("create", "update", "partial_update"):
            text += f" Result: {data['detail']}"
        if len(text) > MAX_DESCRIPTION:
            text = text[: MAX_DESCRIPTION - 3] + "..."

        log_activity(
            user=user,
            action=log_action,
            module=module,
            reference_id=pk if pk is not None else "-",
            description=text,
            ip_address=client_ip(request),
        )
