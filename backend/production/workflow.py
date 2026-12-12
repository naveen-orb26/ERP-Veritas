from .models import ProductionRequest


def update_job_card_status(job_card):

    total = job_card.batches.count()

    prod_complete = job_card.batches.filter(
        status__in=[
            "PRODUCTION_COMPLETE",
            "INSPECTION_COMPLETE",
            "PACKING_COMPLETE",
            "COMPLETED",
        ]
    ).count()

    insp_complete = job_card.batches.filter(
        status__in=[
            "INSPECTION_COMPLETE",
            "PACKING_COMPLETE",
            "COMPLETED",
        ]
    ).count()

    pack_complete = job_card.batches.filter(
        status__in=[
            "PACKING_COMPLETE",
            "COMPLETED",
        ]
    ).count()

    running = job_card.batches.filter(
        status="IN_PROGRESS"
    ).count()

    planned = job_card.batches.filter(
        status__in=[
            "PLANNED",
            "READY",
        ]
    ).count()

    if total == 0:

        status = "READY"

    elif pack_complete == total:

        status = "COMPLETED"

    elif insp_complete == total:

        status = "INSPECTION_COMPLETE"

    elif prod_complete == total:

        status = "PRODUCTION_COMPLETE"

    elif running > 0 or prod_complete > 0:

        status = "IN_PROGRESS"

    else:

        # All batches still waiting.
        status = "READY"

    if job_card.status != status:

        job_card.status = status

        job_card.save(
            update_fields=["status"]
        )
    
def update_production_request_status(request):

    total = request.job_cards.count()

    completed = request.job_cards.filter(
        status__in=[
            "PRODUCTION_COMPLETE",
            "INSPECTION_COMPLETE",
            "PACKING_COMPLETE",
            "COMPLETED",
        ]
    ).count()

    if total == 0:

        status = "PENDING"

    elif completed == total:

        status = "COMPLETED"

    else:

        status = "IN_PROGRESS"

    if request.status != status:

        request.status = status

        request.save(
            update_fields=["status"]
        )

def update_production_workflow(batch):

    job_card = batch.production

    request = job_card.production_request

    update_job_card_status(job_card)

    update_production_request_status(request)
    if request and request.sales_order_line:
        from sales.services import evaluate_sales_order_line_reconciliation
        evaluate_sales_order_line_reconciliation(request.sales_order_line)