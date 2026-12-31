# ERPNext MCP Repository Specification

**Version**: 1.0.0  
**Status**: Active  
**Last Updated**: 2026-12-31

## Overview

`erpnext.asisaga.com` is a Python MCP server that reads ERPNext data. The MVP's
registered tools are read-only; the server does not run agent orchestration or
raise or publish business events.

## Scope

- ERPNext MCP server, financial report facts, and source metadata
- Read-only MVP tool registration and credential requirements
- Tests and package validation
- Boundaries with the external ingest runner and ERPNext

## Repository Role

| Concern | Owner |
|---------|-------|
| ERPNext financial reports and source records | This repository |
| Mapping returned values to canonical facts; scheduled reads and event thresholds/routing | External ingest runner/business agent |
| ERPNext account permissions | ERPNext operator |
| ERPNext storage and report execution | ERPNext |

This server returns facts to its caller. It contains no event publisher, Service
Bus integration, Mind writer, scheduler, or ingest runner.

## Possibility Requirement Status

| Requirement | State | Implementation and boundary |
|-------------|-------|-----------------------------|
| ERP5-1 — Read-only MCP finance facts for the mapped ingest runner | **Implemented at the source boundary** | `read_finance_facts` reads Balance Sheet and Profit and Loss Statement report rows plus submitted Budget records. Scheduling and canonical fact mapping belong to the external ingest runner. |
| ERP5-2 — No events, Service Bus publishing, or Mind writes | **Satisfied** | The server has no such integration; it returns report values only. |
| ERP5-3 — MVP tools are read-only and credentials have read access only | **Partially enforced** | Only the explicit read-only allowlist is registered. Operators must configure an ERPNext account with read-only permissions; this application cannot audit the account's server-side role grants. |
| ERP5-4 — Each value carries source ID, unit/currency, and time; untypable values are missing | **Implemented** | `fact_source.py` emits `source_id`, numeric `value`, `unit`, `as_of`, and `missing`. Missing metadata or non-numeric report values produce `value: null`, never a numeric string. |
| ERP5-5 — No dependency on retired repositories | **Satisfied** | Runtime dependencies and imports contain no `aos-client-sdk`, `aos-dispatcher`, or `realm-of-agents`. |
| V-ERP5-1 — Mapped read returns typed, sourced, timed values without writes | **Covered by tests** | `tests/test_fact_source.py::test_erp5_1_mapped_financial_report_returns_typed_facts_without_writes` exercises report and company-currency reads. |
| V-ERP5-2 — Write tools are absent from the MVP list | **Covered by tests** | `tests/test_fact_source.py::test_erp5_3_mvp_mcp_tool_list_is_read_only` checks the registered MCP tools. |

## Technology Stack

| Component | Technology |
|-----------|-----------|
| Runtime | Python 3.8+ (declared in `pyproject.toml`) |
| MCP framework | `mcp` 1.x and FastMCP |
| ERPNext access | `frappe-client` through `ERPNextClient` |
| Configuration | Pydantic Settings and environment variables |
| Tests | `pytest` |
| Transport entry point | `python -m erpnext_mcp.server` (stdio MCP server) |

## Directory Structure

```
erpnext_mcp/
├── server.py                 # MCP tool registration and server entry point
├── fact_source.py            # Finance report normalization and provenance
├── config.py                 # ERPNext connection settings
├── client/frappe_client.py   # ERPNext read/write API wrapper
├── domains/                  # Existing ERPNext domain operations
└── utils/                    # Field mapping and error response helpers
tests/
├── test_basic.py
├── test_financial_reports.py
└── test_fact_source.py       # ERP5 requirements and vectors
```

Write-oriented domain functions remain in the source for legacy use but are not
registered as MCP tools in the read-only MVP.

## Read-Only Fact Contract

Call `read_finance_facts(source, company, from_date, to_date)`. Supported
sources are `Balance Sheet`, `Profit and Loss Statement`, and submitted
`Budget` records. The financial statements return ERPNext report totals; Budget
records are read directly with pagination to preserve every matching record
and its ID. For each row, the response includes the source record identifier,
numeric value, currency/unit, and an as-of date. Rows without a numeric value or
complete provenance are explicitly marked `missing`.

The configured ERPNext user or API key must have read-only permissions. The
server does not raise events, write to ERPNext, or publish to the Mind/Service
Bus. The ingest runner owns schedules, fact mappings, thresholds, events, and
routing.

## Validation

```bash
pytest tests/ -v
pytest tests/test_fact_source.py -v
```

## References

→ **Fact-source requirements**: `.github/specs/fact-source.md`
→ **Python coding standards**: `.github/instructions/python.instructions.md`  
→ **Project and dependency metadata**: `pyproject.toml`, `requirements.txt`
