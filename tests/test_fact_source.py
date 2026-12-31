"""Tests for the read-only ERPNext financial fact source."""

import ast
import re
from pathlib import Path
from unittest.mock import Mock

from erpnext_mcp import server
from erpnext_mcp.client.frappe_client import ERPNextClient
from erpnext_mcp.fact_source import normalize_financial_report_rows

ROOT = Path(__file__).resolve().parents[1]


def test_erp5_1_mapped_financial_report_returns_typed_facts_without_writes(
    monkeypatch,
):
    """The ingest runner receives sourced values through the MCP tool."""
    fake_client = Mock()
    fake_client.execute_report.return_value = {
        "result": [
            {
                "account": "Cash - ACME",
                "total": 123.45,
                "currency": "USD",
                "date": "2026-12-30",
            }
        ]
    }
    fake_client.get_list.return_value = [{"default_currency": "CAD"}]
    monkeypatch.setattr(
        server,
        "client",
        fake_client,
    )

    result = server.read_finance_facts(
        "Balance Sheet", "ACME", "2026-12-01", "2026-12-31"
    )

    assert result["facts"] == [
        {
            "source_id": "Cash - ACME",
            "value": 123.45,
            "unit": "USD",
            "as_of": "2026-12-30",
            "missing": False,
        }
    ]
    fake_client.execute_report.assert_called_once_with(
        "Balance Sheet",
        {
            "company": "ACME",
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
            "periodicity": "Monthly",
            "filter_based_on": "Date Range",
        },
    )
    fake_client.get_list.assert_called_once_with(
        "Company",
        filters={"name": "ACME"},
        fields=["default_currency"],
        limit=1,
    )
    assert {call[0] for call in fake_client.method_calls} == {
        "execute_report",
        "get_list",
    }


def test_profit_and_loss_report_uses_erpnext_total_values(monkeypatch):
    fake_client = Mock()
    fake_client.execute_report.return_value = {
        "result": [
            {
                "account": "Sales - ACME",
                "total": 900.0,
                "currency": "USD",
            }
        ]
    }
    fake_client.get_list.return_value = [{"default_currency": "USD"}]
    monkeypatch.setattr(server, "client", fake_client)

    result = server.read_finance_facts(
        "Profit and Loss Statement", "ACME", "2026-12-01", "2026-12-31"
    )

    assert result["facts"][0]["source_id"] == "Sales - ACME"
    assert result["facts"][0]["value"] == 900.0
    assert result["facts"][0]["missing"] is False


def test_erp5_4_untyped_financial_values_are_missing_not_text():
    facts = normalize_financial_report_rows(
        [{"account": "Cash - ACME", "balance": "123.45"}],
        ("balance",),
        "USD",
        "2026-12-31",
    )

    assert facts[0]["value"] is None
    assert facts[0]["missing"] is True


def test_erp5_4_financial_fact_requires_source_unit_and_time():
    facts = normalize_financial_report_rows(
        [{"balance": 123.45}],
        ("balance",),
        None,
        "",
    )

    assert facts[0] == {
        "source_id": None,
        "value": None,
        "unit": None,
        "as_of": None,
        "missing": True,
    }


def test_budget_records_are_paginated_and_keep_their_source_ids(monkeypatch):
    budget_rows = [
        {
            "name": f"BUDGET-{index:04}",
            "account": "Payroll",
            "budget_amount": float(index),
            "budget_end_date": "2026-12-31",
        }
        for index in range(103)
    ]
    fake_client = Mock()
    fake_client.get_list.side_effect = [
        budget_rows[:100],
        budget_rows[100:],
        [{"default_currency": "USD"}],
    ]
    monkeypatch.setattr(server, "client", fake_client)

    result = server.read_finance_facts("Budget", "ACME")

    assert len(result["facts"]) == 103
    assert result["facts"][0]["source_id"] == "BUDGET-0000"
    assert result["facts"][-1]["source_id"] == "BUDGET-0102"
    assert all(fact["missing"] is False for fact in result["facts"])
    assert fake_client.get_list.call_args_list[0].args[0] == "Budget"
    assert fake_client.get_list.call_args_list[1].kwargs["start"] == 100
    assert not fake_client.execute_report.called


def test_erpnext_client_maps_list_pagination_arguments():
    client = ERPNextClient.__new__(ERPNextClient)
    client.client = Mock()
    client.client.get_list.return_value = []

    client.get_list("Budget", fields=["name"], limit=100, start=100)

    client.client.get_list.assert_called_once_with(
        "Budget",
        filters=None,
        fields=["name"],
        limit_start=100,
        limit_page_length=100,
    )

    client.client.get_list.reset_mock()
    client.get_list("Account")

    client.client.get_list.assert_called_once_with(
        "Account",
        filters=None,
        limit_start=0,
        limit_page_length=20,
    )


def test_erp5_3_mvp_mcp_tool_list_is_read_only():
    names = {tool.name for tool in server.app._tool_manager.list_tools()}

    assert names == server.READ_ONLY_TOOLS
    assert "read_finance_facts" in names
    assert not any(
        name.startswith(
            (
                "create_",
                "update_",
                "delete_",
                "approve_",
                "submit_",
                "start_",
                "complete_",
                "mark_",
                "log_",
                "convert_",
                "transfer_",
                "assign_",
                "close_",
                "backup_",
                "bulk_",
            )
        )
        for name in names
    )


def test_erp5_3_read_only_erpnext_credential_is_required():
    readme = (ROOT / "README.md").read_text()

    assert (
        "Configure the ERPNext username or API key with read-only permissions."
        in readme
    )


def test_erp5_2_server_has_no_event_service_bus_or_mind_integration():
    source_files = (ROOT / "erpnext_mcp").rglob("*.py")
    source = "\n".join(path.read_text().lower() for path in source_files)

    assert not any(
        marker in source
        for marker in (
            "servicebus",
            "service bus",
            "publish_event",
            "raise_event",
            "mind",
        )
    )


def test_erp5_5_retired_repositories_are_not_runtime_dependencies():
    project_metadata = (ROOT / "pyproject.toml").read_text()
    match = re.search(r"dependencies\s*=\s*\[(.*?)\]", project_metadata, re.S)
    dependency_block = match.group(1).lower()
    requirements = (ROOT / "requirements.txt").read_text().lower()
    retired = ("aos-client-sdk", "aos-dispatcher", "realm-of-agents")

    for package in retired:
        assert package not in dependency_block
        assert package not in requirements

    for path in (ROOT / "erpnext_mcp").rglob("*.py"):
        tree = ast.parse(path.read_text())
        imported_modules = [
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        ] + [
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        ]
        assert all(
            all(package not in module for package in retired)
            for module in imported_modules
        )
