# ERP-Veritas documentation

Start with the project handover in [`../CLAUDE.md`](../CLAUDE.md): owner decisions, business rules, status of
every stage and the roadmap. The files here explain how the system is built and how to work on it.

| Document | What it covers | How it is kept current |
|---|---|---|
| [architecture-overview.md](architecture-overview.md) | Layers, apps, cross-cutting pieces (roles, audit, stock engine, alerts), deployment | By hand |
| [workflows.md](workflows.md) | The business flows end to end: order → production → inspection → packing → dispatch → Tally, stock and materials, payments | By hand |
| [developer-onboarding.md](developer-onboarding.md) | Setting up, running, testing and releasing | By hand |
| [naming-conventions.md](naming-conventions.md) | Code naming and the document number formats | By hand |
| [er-diagrams.md](er-diagrams.md) | ER diagrams (Mermaid) per functional area | **Generated** |
| [erp-schema.md](erp-schema.md) | Every model: table, fields, types, choices, relations | **Generated** |
| [api-contracts.md](api-contracts.md) | Every API endpoint: methods, action, minimum role, serializer | **Generated** |
| [packing-specifications.md](packing-specifications.md) | Standard packet sizes per product type (to be filled in by the business) | By the business team |

Generated files come from the code:

```powershell
cd backend
python manage.py generate_docs          # rewrite er-diagrams.md, erp-schema.md, api-contracts.md
python manage.py generate_docs --check  # fail if they are out of date
```

Run it after changing a model, serializer, view or URL. Do not edit those three files by hand.
