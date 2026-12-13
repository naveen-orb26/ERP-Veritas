"""
What the activity-log middleware records, in one place (P2-B).

Every successful write request (POST/PUT/PATCH/DELETE) to the API is logged
once, at the API boundary, with the user, IP, module, the record's readable
reference and the submitted values. Add a viewset here only to give it a
nicer name or to skip it; anything unlisted is still logged under a name
derived from its class.
"""

# Viewset / view class name -> (module key stored in ActivityLog.module, label)
MODULES = {
    "SalesOrderViewSet": ("SalesOrder", "Sales order"),
    "SalesOrderLineViewSet": ("SalesOrderLine", "Sales order line"),
    "CustomerViewSet": ("Customer", "Customer"),
    "ProductViewSet": ("Product", "Product"),
    "RecipeViewSet": ("Recipe", "Recipe"),
    "DevelopmentSampleViewSet": ("DevelopmentSample", "Development sample"),
    "VendorViewSet": ("Vendor", "Vendor"),
    "RawMaterialViewSet": ("RawMaterial", "Raw material"),
    "MaterialSourceViewSet": ("MaterialSource", "Material source"),
    "WarehouseViewSet": ("Warehouse", "Warehouse"),
    "StockLedgerViewSet": ("StockLedger", "Stock ledger entry"),
    "PurchaseOrderViewSet": ("PurchaseOrder", "Purchase order"),
    "GRNViewSet": ("GRN", "Goods receipt"),
    "ProductionRequestViewSet": ("ProductionRequest", "Production request"),
    "ProductionViewSet": ("JobCard", "Job card"),
    "ProductionBatchViewSet": ("ProductionBatch", "Production batch"),
    "BatchStageViewSet": ("BatchStage", "Batch stage"),
    "InspectionViewSet": ("Inspection", "Inspection"),
    "PacketViewSet": ("Packet", "Packet"),
    "ScrapLogViewSet": ("ScrapLog", "Scrap log"),
    "FinishedStockPacketViewSet": ("FinishedStock", "Finished stock packet"),
    "StockReworkOperationViewSet": ("StockRework", "Stock rework"),
    "DispatchViewSet": ("Dispatch", "Dispatch"),
    "CompanyProfileView": ("CompanyProfile", "Company profile"),
}

# Views whose writes are logged elsewhere (services or explicit calls).
# Invoice drafts and payments log inside invoicing/services.py and
# invoicing/views.py; sign-in/out are logged in authentication/views.py.
SKIP_VIEWS = {
    "SalesInvoiceViewSet",
    # Company profile changes log proposal/approval/rejection themselves.
    "CompanyProfileChangeViewSet",
    "PaymentViewSet",
    "LoginView",
    "LogoutView",
    "RefreshView",
}

# (view class, action) pairs whose service already writes the log entry.
SKIP_ACTIONS = {
    ("DispatchViewSet", "generate_invoice"),
    # Job card material services write their own detailed entries.
    ("ProductionViewSet", "scale_materials"),
    ("ProductionViewSet", "issue_materials"),
    ("ProductionViewSet", "return_materials"),
}

# Viewset action -> (ActivityLog.action, past-tense verb for the description)
ACTIONS = {
    "create": ("CREATE", "created"),
    "update": ("UPDATE", "updated"),
    "partial_update": ("UPDATE", "updated"),
    "destroy": ("DELETE", "deleted"),
    # plain APIViews (no viewset action): the HTTP method
    "put": ("UPDATE", "updated"),
    "patch": ("UPDATE", "updated"),
    "post": ("CREATE", "created"),
    "delete": ("DELETE", "deleted"),
    # sales
    "confirm": ("APPROVE", "confirmed"),
    "hold": ("STATUS_CHANGE", "put on hold"),
    "resume": ("STATUS_CHANGE", "resumed"),
    "cancel": ("CANCEL", "cancelled"),
    "mark_in_production": ("STATUS_CHANGE", "marked in production"),
    "mark_qc_pending": ("STATUS_CHANGE", "marked QC pending"),
    "mark_ready_dispatch": ("STATUS_CHANGE", "marked ready for dispatch"),
    "resolve_surplus": ("UPDATE", "surplus decision recorded"),
    "resolve_shortage": ("UPDATE", "shortage decision recorded"),
    # production
    "start_stage": ("STATUS_CHANGE", "stage started"),
    "complete_stage": ("STATUS_CHANGE", "stage completed"),
    # inspection / packing / stock
    "resolve_rejection": ("UPDATE", "rejection resolved"),
    "generate_packets": ("CREATE", "packets generated"),
    "pack_reserved": ("STATUS_CHANGE", "reserved stock packed"),
    "send_to_rework": ("CREATE", "sent to rework"),
    "allocate_to_order": ("UPDATE", "allocated to an order"),
    "record_loss": ("UPDATE", "process loss recorded"),
    "complete_qc": ("APPROVE", "rework QC completed"),
    "cancel_operation": ("CANCEL", "cancelled"),
    # dispatch
    "mark_dispatched": ("STATUS_CHANGE", "dispatch confirmed (goods shipped)"),
    "confirm_delivery": ("STATUS_CHANGE", "delivery confirmed"),
    # purchasing / samples
    "approve": ("APPROVE", "approved"),
    "reject": ("STATUS_CHANGE", "rejected"),
}

# Fields that identify a record to a person, checked in order.
LABEL_FIELDS = (
    "order_number",
    "dispatch_number",
    "job_card_number",
    "batch_number",
    "packet_number",
    "rework_number",
    "scrap_number",
    "invoice_number",
    "grn_number",
    "po_number",
    "sr_number",
    "customer_code",
    "vendor_code",
    "material_code",
    "sm_code",
    "warehouse_code",
    "reference_code",
    "name",
)

# Never copied into a log description.
SENSITIVE_FIELDS = {"password", "token", "access", "refresh", "secret"}
