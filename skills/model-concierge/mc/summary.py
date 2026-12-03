from pathlib import Path
from mc.report import Report


def _format_tokens(tokens: int) -> str:
    """Format tokens as 1.2M or 34.5k."""
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M"
    elif tokens >= 1_000:
        return f"{tokens / 1_000:.1f}k"
    else:
        return str(tokens)


def _format_money(dollars: float) -> str:
    """Format money as $1,234.56."""
    return f"${dollars:,.2f}"


def render(report: Report, pdf_path: Path) -> str:
    """Render a short CLI summary of the report."""

    if report.tokens_total == 0:
        return f"""Model Concierge Report
Period: {report.period[0]} to {report.period[1]} ({report.days} days)

No data for this period.

PDF: {pdf_path}
"""

    lines = [
        "Model Concierge Report",
        f"Period: {report.period[0]} to {report.period[1]} ({report.days} days)",
        "",
        f"Tokens: {_format_tokens(report.tokens_total)} | Cost: {_format_money(report.cost_actual)}",
        f"Saved vs all-Opus: {_format_money(report.saved_vs_opus)} ({report.saved_vs_opus_pct:.1f}%)",
        f"Context saving (est.): {_format_money(report.saved_context_cost)}",
        "",
        f"Monthly: {_format_money(report.monthly_projection)} | Annual: {_format_money(report.annual_projection)}" + (
            f" (×{report.engineers})" if report.engineers > 1 else ""
        ),
        "",
    ]

    # Top tickets
    if report.by_ticket:
        top_3 = report.by_ticket[:3]
        lines.append(f"Top tickets: {', '.join(t['ticket'] for t in top_3)}")

    # Tier share
    if report.tier_share:
        total = sum(report.tier_share.values())
        tier_pcts = {k: v / total * 100 for k, v in report.tier_share.items()}
        tier_str = ", ".join(f"{k}: {v:.0f}%" for k, v in tier_pcts.items())
        lines.append(f"Tier distribution: {tier_str}")

    # Escalation rate
    lines.append(f"Escalation rate: {report.escalation_rate:.1%}")

    lines.append("")
    lines.append(f"PDF: {pdf_path}")

    return "\n".join(lines)


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def render_tasks(report: Report) -> str:
    lines = [f"Per-Task Breakdown (last {report.days} days)", "━" * 72]
    if not report.task_breakdowns:
        lines.append("No delegated tasks in this period.")
        return "\n".join(lines)

    lines.append(f"{'Task':<30} {'Ticket':<10} {'Tier':<7} {'Runs':>4} {'Tokens':>8} {'Cost':>10}")
    lines.append("─" * 72)
    for b in report.task_breakdowns:
        lines.append(
            f"{_truncate(b.task, 30):<30} {_truncate(b.ticket, 10):<10} {b.tier:<7} {b.executions:>4} "
            f"{_format_tokens(b.tokens_total):>8} {_format_money(b.cost_total):>10}"
        )

    if report.by_tier:
        total_runs = sum(t.executions for t in report.by_tier.values()) or 1
        total_cost = sum(t.cost_total for t in report.by_tier.values()) or 1
        lines.append("")
        lines.append("By tier (runs = initial routing, cost = actual execution):")
        for tier, t in sorted(report.by_tier.items(), key=lambda kv: kv[1].cost_total, reverse=True):
            lines.append(
                f"  {tier:<7} runs {t.executions:>3} ({t.executions / total_runs:>4.0%})  "
                f"cost {_format_money(t.cost_total):>10} ({t.cost_total / total_cost:>4.0%})"
            )
    return "\n".join(lines)
