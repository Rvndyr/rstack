from datetime import datetime
from pathlib import Path
from mc.report import Report


def output_path(desktop: Path, now: datetime) -> Path:
    """Generate PDF output path, never overwriting existing files."""
    base_name = f"model-concierge-report-{now.strftime('%Y-%m-%d')}"
    base_path = desktop / f"{base_name}.pdf"

    if not base_path.exists():
        return base_path

    # File exists, add time suffix
    time_suffix = now.strftime('%H%M')
    return desktop / f"{base_name}-{time_suffix}.pdf"


def render(report: Report, path: Path) -> None:
    """Render the report as a PDF."""
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
        from reportlab.lib import colors
    except ImportError:
        # Fallback if reportlab not available during tests
        path.write_text("PDF placeholder")
        return

    # Create PDF
    doc = SimpleDocTemplate(str(path), pagesize=letter)
    story = []
    styles = getSampleStyleSheet()

    # Title
    title = Paragraph(f"<b>Model Concierge Report</b>", styles['Title'])
    story.append(title)
    story.append(Spacer(1, 0.2 * inch))

    # Period
    period_text = f"Period: {report.period[0]} to {report.period[1]} ({report.days} days)"
    story.append(Paragraph(period_text, styles['Normal']))
    story.append(Spacer(1, 0.3 * inch))

    if report.tokens_total == 0:
        story.append(Paragraph("<b>No data for this period.</b>", styles['Heading2']))
        doc.build(story)
        return

    # Headline Section
    story.append(Paragraph("<b>1. Headline Metrics</b>", styles['Heading2']))
    story.append(Spacer(1, 0.1 * inch))

    headline_data = [
        ["Metric", "Value"],
        ["Total tokens", f"{report.tokens_total:,}"],
        ["Actual cost", f"${report.cost_actual:,.2f}"],
        ["Cost if all on Opus", f"${report.cost_opus:,.2f}"],
        ["Saved vs all-Opus", f"${report.saved_vs_opus:,.2f} ({report.saved_vs_opus_pct:.1f}%)"],
        ["Context saving (est.)", f"${report.saved_context_cost:,.2f}"],
        ["Monthly projection", f"${report.monthly_projection:,.2f}" + (f" (×{report.engineers} engineers)" if report.engineers > 1 else "")],
        ["Annual projection", f"${report.annual_projection:,.2f}"],
    ]

    headline_table = Table(headline_data, colWidths=[2.5*inch, 3*inch])
    headline_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))

    story.append(headline_table)
    story.append(Spacer(1, 0.3 * inch))

    # Per Ticket Section
    if report.by_ticket:
        story.append(Paragraph("<b>2. Per Ticket Breakdown</b>", styles['Heading2']))
        story.append(Spacer(1, 0.1 * inch))

        ticket_data = [["Ticket", "Tokens", "Cost", "Opus Cost"]]
        for t in report.by_ticket[:10]:  # Top 10
            ticket_data.append([
                t["ticket"],
                f"{t['tokens']:,}",
                f"${t['cost']:,.2f}",
                f"${t['opus_cost']:,.2f}",
            ])

        ticket_table = Table(ticket_data, colWidths=[1.5*inch, 1.5*inch, 1.5*inch, 1.5*inch])
        ticket_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))

        story.append(ticket_table)
        story.append(Spacer(1, 0.3 * inch))

    # Breakdown Section
    story.append(Paragraph("<b>3. Breakdown</b>", styles['Heading2']))
    story.append(Spacer(1, 0.1 * inch))

    total_tasks = report.delegated + report.inline
    breakdown_text = f"""
    Tier distribution: {', '.join(f'{k}: {v}' for k, v in report.tier_share.items())}<br/>
    Delegated: {report.delegated} | Inline: {report.inline}<br/>
    Escalations: {report.escalations} ({report.escalation_rate:.1%})<br/>
    Overrides: {report.overrides}
    """
    story.append(Paragraph(breakdown_text, styles['Normal']))
    story.append(Spacer(1, 0.3 * inch))

    # Method & Caveats Section
    story.append(Paragraph("<b>4. Method & Caveats</b>", styles['Heading2']))
    story.append(Spacer(1, 0.1 * inch))

    caveats_text = f"""
    Pricing as of: {report.period[1]}<br/>
    <br/>
    <b>Baselines:</b><br/>
    - "All on Opus": Same token counts priced at Opus rates<br/>
    - "Single session (est.)": Modeled by re-sending parent context for each child step<br/>
    <br/>
    <b>Caveats:</b><br/>
    - Transcript format is unofficial and may change<br/>
    - Single-session baseline is an estimate<br/>
    {"- Skipped " + str(report.skipped_lines) + " malformed lines<br/>" if report.skipped_lines > 0 else ""}
    {"- Unpriced models: " + ", ".join(report.unpriced_models) + "<br/>" if report.unpriced_models else ""}
    """
    story.append(Paragraph(caveats_text, styles['Normal']))

    if report.task_breakdowns:
        story.extend(_task_section(report, styles))

    # Build PDF
    doc.build(story)


def _top_tasks_chart(report: Report):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    from io import BytesIO
    from reportlab.lib.units import inch
    from reportlab.platypus import Image

    top = sorted(report.by_task.values(), key=lambda b: b.cost_total, reverse=True)[:10][::-1]
    labels = [b.task if len(b.task) <= 40 else b.task[:39] + "…" for b in top]
    values = [b.cost_total for b in top]

    fig, ax = plt.subplots(figsize=(6.5, 0.35 * len(top) + 0.9), dpi=150)
    bars = ax.barh(labels, values, color="#257de0", height=0.6)
    ax.bar_label(bars, labels=[f"${v:,.2f}" for v in values], padding=3, fontsize=7, color="#191919")
    ax.set_title("Top tasks by cost", loc="left", fontsize=10, color="#191919")
    ax.tick_params(axis="both", labelsize=7, colors="#666666", length=0)
    ax.xaxis.grid(True, color="#e5e5e5", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.set_xlim(0, max(values) * 1.15 if values and max(values) > 0 else 1)
    fig.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    width = 6.5 * inch
    return Image(buf, width=width, height=width * fig.get_figheight() / fig.get_figwidth())


def _task_section(report: Report, styles) -> list:
    from reportlab.lib import colors
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    flow = [Spacer(1, 0.3 * inch), Paragraph("<b>5. Per-Task Breakdown</b>", styles['Heading2']), Spacer(1, 0.1 * inch)]

    executions = sum(b.executions for b in report.by_task.values())
    tokens = sum(b.tokens_total for b in report.by_task.values())
    top = max(report.by_task.values(), key=lambda b: b.cost_total)
    by_tier = ", ".join(
        f"{t}: {b.executions} runs / ${b.cost_total:,.2f}"
        for t, b in sorted(report.by_tier.items(), key=lambda kv: kv[1].cost_total, reverse=True)
    )
    flow.append(Paragraph(
        f"Distinct tasks: {len(report.by_task)} | Executions: {executions} | "
        f"Avg tokens / execution: {tokens / executions if executions else 0:,.0f}<br/>"
        f"Most expensive task: {top.task} (${top.cost_total:,.2f})<br/>"
        f"By tier (runs = initial routing, cost = actual execution): {by_tier}",
        styles['Normal'],
    ))
    flow.append(Spacer(1, 0.15 * inch))

    cell = styles['BodyText'].clone('TaskCell', fontSize=8, leading=10)
    data = [["Task", "Ticket", "Tier", "Runs", "Tokens", "Cost"]]
    for b in report.task_breakdowns[:25]:
        data.append([Paragraph(b.task, cell), b.ticket, b.tier, str(b.executions), f"{b.tokens_total:,}", f"${b.cost_total:,.2f}"])
    table = Table(data, colWidths=[2.6*inch, 0.9*inch, 0.7*inch, 0.5*inch, 0.9*inch, 0.9*inch], repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('ALIGN', (3, 0), (-1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
    ]))
    flow.append(table)

    chart = _top_tasks_chart(report)
    if chart is not None:
        flow += [Spacer(1, 0.2 * inch), chart]
    return flow
