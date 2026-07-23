"""Tests for the mcp condition + per-condition tool policy and discipline assertion (ADR-0008)."""
from eval.harness import conditions
from eval.harness.conditions import McpCondition, NoContextCondition


def test_mcp_registered():
    assert "mcp" in conditions.available_conditions()
    assert isinstance(conditions.get_condition("mcp"), McpCondition)


def test_no_context_policy_denies_everything():
    pol = NoContextCondition().cli_policy()
    assert pol.allowed_tools is None
    assert pol.mcp_config is None
    assert "ToolSearch" in pol.disallowed_tools     # discovery meta-tool denied too
    assert "WebFetch" in pol.disallowed_tools


def test_mcp_policy_allows_only_sailpoint_and_discovery():
    pol = McpCondition().cli_policy()
    assert pol.allowed_tools == ["mcp__sailpoint__*", "ToolSearch"]
    assert "ToolSearch" not in pol.disallowed_tools  # discovery must stay available
    assert "WebFetch" in pol.disallowed_tools        # everything else denied
    assert pol.mcp_config.endswith(".mcp.json")
    assert pol.strict_mcp is True
    assert pol.permission_mode == "bypassPermissions"


def test_no_context_check_tools():
    c = NoContextCondition()
    ok, _ = c.check_tools([])
    assert ok
    bad_ok, detail = c.check_tools([{"name": "WebFetch"}])
    assert not bad_ok and "WebFetch" in detail


def test_mcp_check_tools_allows_sailpoint_and_toolsearch():
    c = McpCondition()
    ok, detail = c.check_tools([{"name": "ToolSearch"},
                                {"name": "mcp__sailpoint__get_scopes"}])
    assert ok and "1 call" in detail
    # zero sailpoint calls is allowed (a finding, not a violation)
    ok2, detail2 = c.check_tools([])
    assert ok2 and "from memory" in detail2
    # a non-sailpoint tool is a violation
    bad, detail3 = c.check_tools([{"name": "Bash"}])
    assert not bad and "Bash" in detail3
