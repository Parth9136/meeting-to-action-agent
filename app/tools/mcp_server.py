"""Optional MCP server exposing the same tools.

Install with:  pip install mcp
Run with:      python -m app.tools.mcp_server
Then point any MCP client at it to let the agent discover these tools dynamically.
"""

from app.tools import jira, slack

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # pragma: no cover - optional dependency
    FastMCP = None


if FastMCP is not None:
    mcp = FastMCP("meeting-actions")

    @mcp.tool()
    def create_jira_issue(text: str, owner: str = "", quote: str = "", due: str = "") -> str:
        """Create a Jira task from a meeting action item."""
        result = jira.create_issue(
            {
                "text": text,
                "owner": owner or None,
                "due_date": due or None,
                "source_quote": quote,
            }
        )
        return f"Created {result['key']}: {text}"

    @mcp.tool()
    def update_jira_status(key: str, status: str = "Done") -> str:
        """Transition an existing Jira issue to a new status."""
        result = jira.update_status(key, status)
        return f"{key} -> {result['status']} ({result.get('note', '')})"

    @mcp.tool()
    def send_slack_recap(text: str, channel: str = "") -> str:
        """Post a meeting recap to Slack."""
        result = slack.send_message(text, channel or None)
        return f"Slack ok={result['ok']} mode={result['mode']}"

    def run() -> None:
        mcp.run()

else:  # pragma: no cover

    def run() -> None:
        raise SystemExit("MCP support is optional. Install it with: pip install mcp")


if __name__ == "__main__":
    run()
