def complete_inspection_workflow(
    inspection
):

    batch = inspection.batch

    batch.status = (
        "INSPECTION_COMPLETE"
    )

    batch.save(
        update_fields=["status"]
    )