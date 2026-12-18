
"""Generate the RoutePulse Excel Weekly Business Review."""

from pathlib import Path
from datetime import datetime, timezone

import duckdb

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.chart import LineChart, BarChart, Reference
from openpyxl.formatting.rule import ColorScaleRule


ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"

REPORT_PATH = ROOT / "reports" / "RoutePulse_WBR.xlsx"

NAVY = "172B4D"
TEAL = "007F86"
WHITE = "FFFFFF"
LIGHT_BLUE = "EAF2F8"
DARK = "243447"


def write_table(workbook, name, dataframe):

    ws = workbook.create_sheet(name)

    ws.append(list(dataframe.columns))

    for row in dataframe.itertuples(index=False, name=None):

        values = []

        for value in row:

            if value is None:
                values.append(None)

            elif hasattr(value, "to_pydatetime"):
                values.append(value.to_pydatetime())

            else:
                values.append(value)

        ws.append(values)

    for cell in ws[1]:

        cell.fill = PatternFill(
            "solid", fgColor=NAVY
        )

        cell.font = Font(
            bold=True, color=WHITE
        )

        cell.alignment = Alignment(
            vertical="center", wrap_text=True
        )

    ws.row_dimensions[1].height = 32

    for row in ws.iter_rows(min_row=2):

        for cell in row:

            cell.font = Font(
                color=DARK, size=11
            )

            if cell.row % 2 == 0:

                cell.fill = PatternFill(
                    "solid", fgColor=LIGHT_BLUE
                )

            header = str(
                ws.cell(1, cell.column).value
            )

            if isinstance(cell.value, datetime):

                cell.number_format = "yyyy-mm-dd"

            elif isinstance(cell.value, (int, float)):

                if header.endswith("_pct"):

                    # SQL percentages are already scaled to 0-100.
                    cell.number_format = '0.00"%"'

                elif header.endswith("_pp"):

                    cell.number_format = '0.00" pp"'

                elif isinstance(cell.value, int):

                    cell.number_format = "#,##0"

                else:

                    cell.number_format = "#,##0.00"

    for column in ws.columns:

        column_letter = get_column_letter(
            column[0].column
        )

        max_length = max(
            len(str(cell.value))
            if cell.value is not None else 0
            for cell in column
        )

        ws.column_dimensions[column_letter].width = min(
            max(max_length + 3, 15), 65
        )

    ws.freeze_panes = "A2"

    ws.auto_filter.ref = ws.dimensions

    ws.sheet_view.showGridLines = False

    ws.sheet_properties.pageSetUpPr.fitToPage = True

    return ws


def add_chart(ws, title, category_column,
              value_column, anchor, chart_type="bar"):

    chart = (
        LineChart()
        if chart_type == "line"
        else BarChart()
    )

    chart.title = title

    chart.style = 10

    chart.height = 9

    chart.width = 20

    chart.legend = None

    data = Reference(
        ws,
        min_col=value_column,
        min_row=1,
        max_row=ws.max_row
    )

    categories = Reference(
        ws,
        min_col=category_column,
        min_row=2,
        max_row=ws.max_row
    )

    chart.add_data(
        data, titles_from_data=True
    )

    chart.set_categories(categories)

    ws.add_chart(chart, anchor)


def main():

    print("=" * 70)
    print("ROUTEPULSE - AUTOMATED EXCEL WBR")
    print("=" * 70)

    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)

    REPORT_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    with duckdb.connect(
        str(DB_PATH), read_only=True
    ) as con:

        overview = con.execute("""
            SELECT
                MIN(route_date) AS first_route_date,
                MAX(route_date) AS last_route_date,
                COUNT(*) AS total_routes,
                COUNT(DISTINCT station_code)
                    AS total_stations,
                SUM(total_packages) AS total_packages,
                SUM(delivered_packages)
                    AS delivered_packages,
                SUM(non_delivered_packages)
                    AS non_delivered_packages,
                ROUND(
                    100.0 * SUM(delivered_packages)
                    / NULLIF(SUM(total_packages), 0), 2
                ) AS delivery_success_rate_pct,
                ROUND(
                    AVG(estimated_volume_utilization_pct), 2
                ) AS avg_volume_utilization_pct,
                SUM(is_flagged_route) AS flagged_routes,
                ROUND(
                    100.0 * SUM(is_flagged_route)
                    / NULLIF(COUNT(*), 0), 2
                ) AS flagged_route_rate_pct,
                COUNT(*) FILTER (
                    WHERE exception_severity = 'Critical'
                ) AS critical_routes,
                COUNT(*) FILTER (
                    WHERE exception_severity = 'High'
                ) AS high_priority_routes
            FROM route_exceptions
        """).df()

        weekly = con.execute("""
            SELECT
                week_start,
                observed_days,
                total_routes,
                total_packages::BIGINT AS total_packages,
                non_delivered_packages::BIGINT
                    AS non_delivered_packages,
                delivery_success_rate_pct,
                wow_package_growth_pct,
                wow_delivery_change_pp,
                rolling_4week_delivery_rate_pct,
                delivery_trend,
                week_coverage_status
            FROM weekly_metrics
            ORDER BY week_start
        """).df()

        stations = con.execute("""
            SELECT
                station_code,
                total_routes,
                total_packages::BIGINT AS total_packages,
                non_delivered_packages::BIGINT
                    AS non_delivered_packages,
                delivery_success_rate_pct,
                exception_rate_pct,
                exception_contribution_pct,
                avg_volume_utilization_pct,
                performance_gap_pp,
                delivery_performance_rank,
                benchmark_status
            FROM station_metrics
            ORDER BY delivery_performance_rank,
                     station_code
        """).df()

        exceptions = con.execute("""
            SELECT
                exception_severity,
                COUNT(*) AS route_count,
                SUM(total_packages)::BIGINT
                    AS total_packages,
                SUM(non_delivered_packages)::BIGINT
                    AS non_delivered_packages,
                ROUND(
                    100.0 * COUNT(*)
                    / NULLIF(SUM(COUNT(*)) OVER (), 0), 2
                ) AS route_share_pct
            FROM route_exceptions
            GROUP BY exception_severity
            ORDER BY
                CASE exception_severity
                    WHEN 'Critical' THEN 1
                    WHEN 'High' THEN 2
                    WHEN 'Medium' THEN 3
                    WHEN 'Insufficient Data' THEN 4
                    ELSE 5
                END
        """).df()

        investigation = con.execute("""
            SELECT
                investigation_rank,
                route_id,
                station_code,
                route_date,
                exception_severity,
                priority_score,
                exception_count,
                total_packages,
                non_delivered_packages,
                delivery_success_rate_pct,
                estimated_volume_utilization_pct,
                recommended_action
            FROM route_exceptions
            WHERE is_flagged_route = 1
               OR insufficient_data_flag = 1
            ORDER BY investigation_rank, route_id
        """).df()

    workbook = Workbook()

    summary = workbook.active

    summary.title = "Executive Summary"

    summary.merge_cells("A1:D2")

    summary["A1"] = "ROUTEPULSE | WEEKLY BUSINESS REVIEW"

    summary["A1"].font = Font(
        size=20, bold=True, color=WHITE
    )

    summary["A1"].fill = PatternFill(
        "solid", fgColor=NAVY
    )

    summary["A1"].alignment = Alignment(
        vertical="center"
    )

    summary["A4"] = "Historical last-mile operations"

    summary["A5"] = "Generated (UTC)"

    summary["B5"] = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")

    summary["A7"] = "Business KPI"

    summary["B7"] = "Value"

    for cell in summary[7][:2]:

        cell.fill = PatternFill(
            "solid", fgColor=TEAL
        )

        cell.font = Font(
            bold=True, color=WHITE
        )

    for index, column in enumerate(
        overview.columns, start=8
    ):

        value = overview.iloc[0][column]

        summary.cell(
            index, 1,
            column.replace("_", " ").title()
        )

        target = summary.cell(index, 2)

        if hasattr(value, "to_pydatetime"):

            target.value = value.to_pydatetime()

            target.number_format = "yyyy-mm-dd"

        elif hasattr(value, "item"):

            target.value = value.item()

        else:

            target.value = value

        if column.endswith("_pct"):

            target.number_format = '0.00"%"'

        elif isinstance(target.value, (int, float)):

            target.number_format = "#,##0"

        for cell in summary[index][:2]:

            cell.font = Font(
                color=DARK, size=11
            )

            if index % 2 == 0:

                cell.fill = PatternFill(
                    "solid", fgColor=LIGHT_BLUE
                )

    summary.column_dimensions["A"].width = 40
    summary.column_dimensions["B"].width = 25
    summary.column_dimensions["C"].width = 15
    summary.column_dimensions["D"].width = 15

    summary.sheet_view.showGridLines = False

    summary.freeze_panes = "A8"

    summary["A23"] = "Important reporting note"

    summary["A23"].font = Font(
        bold=True, color=TEAL
    )

    summary.merge_cells("A24:D26")

    summary["A24"] = (
        "This report describes historical sampled "
        "last-mile data. Weekly volume changes may "
        "reflect dataset coverage rather than actual "
        "changes in customer demand."
    )

    summary["A24"].alignment = Alignment(
        wrap_text=True, vertical="top"
    )

    weekly_ws = write_table(
        workbook, "Weekly Trends", weekly
    )

    station_ws = write_table(
        workbook, "Station Scorecard", stations
    )

    exception_ws = write_table(
        workbook, "Exception Summary", exceptions
    )

    queue_ws = write_table(
        workbook, "Investigation Queue", investigation
    )

    add_chart(
        weekly_ws,
        "Weekly Package Volume",
        1, 4, "A11"
    )

    add_chart(
        weekly_ws,
        "Weekly Delivery Success Rate (%)",
        1, 6, "L11",
        chart_type="line"
    )

    add_chart(
        station_ws,
        "Station Non-Delivered Packages",
        1, 4, "A22"
    )

    add_chart(
        exception_ws,
        "Routes by Exception Severity",
        1, 2, "A9"
    )

    station_ws.conditional_formatting.add(
        f"E2:E{station_ws.max_row}",
        ColorScaleRule(
            start_type="min",
            start_color="F8696B",
            mid_type="percentile",
            mid_value=50,
            mid_color="FFEB84",
            end_type="max",
            end_color="63BE7B"
        )
    )

    severity_colors = {
        "Critical": "FFC7CE",
        "High": "FCE4D6",
        "Medium": "FFF2CC",
        "Normal": "E2F0D9",
        "Insufficient Data": "E7E6E6"
    }

    for row in queue_ws.iter_rows(min_row=2):

        severity = row[4].value

        if severity in severity_colors:

            row[4].fill = PatternFill(
                "solid",
                fgColor=severity_colors[severity]
            )

        row[11].alignment = Alignment(
            wrap_text=True, vertical="top"
        )

        queue_ws.row_dimensions[row[0].row].height = 60

    methodology = workbook.create_sheet(
        "Methodology"
    )

    notes = [
        ("Topic", "Definition / Limitation"),
        (
            "Dataset",
            "Amazon Last Mile Routing Research Challenge"
        ),
        (
            "Source",
            "https://registry.opendata.aws/"
            "amazon-last-mile-challenges/"
        ),
        (
            "License",
            "Creative Commons Attribution-"
            "NonCommercial 4.0 International"
        ),
        (
            "Project scope",
            "Independent educational analytics project; "
            "not affiliated with or endorsed by Amazon."
        ),
        (
            "Delivery success rate",
            "Delivered packages divided by total "
            "packages, multiplied by 100."
        ),
        (
            "Non-delivered packages",
            "Delivery attempted plus rejected packages."
        ),
        (
            "Estimated volume utilization",
            "Known package volume divided by vehicle "
            "capacity. Not actual vehicle occupancy."
        ),
        (
            "Planned service workload",
            "Sum of planned package service time. "
            "Excludes travel duration."
        ),
        (
            "Exception rules",
            "Illustrative thresholds and weights; "
            "not official Amazon performance targets."
        ),
        (
            "Workload thresholds",
            "Network-wide 90th percentiles."
        ),
        (
            "Investigation priority",
            "Weighted rule-based score; "
            "not a predictive risk model."
        ),
        (
            "Weekly coverage",
            "Observed dates do not establish complete "
            "operational coverage."
        ),
        (
            "Rolling delivery rate",
            "Package-weighted rate over the current "
            "and preceding three calendar weeks."
        ),
        (
            "Recommendations",
            "Investigation suggestions, not confirmed "
            "root causes or guaranteed improvements."
        ),
        (
            "Data sharing",
            "Generated reports are kept local. "
            "Review licensing before external sharing."
        )
    ]

    for note in notes:

        methodology.append(note)

    for cell in methodology[1]:

        cell.fill = PatternFill(
            "solid", fgColor=NAVY
        )

        cell.font = Font(
            bold=True, color=WHITE
        )

    methodology.column_dimensions["A"].width = 32

    methodology.column_dimensions["B"].width = 100

    for row in methodology.iter_rows(min_row=2):

        row[1].alignment = Alignment(
            wrap_text=True, vertical="center"
        )

        methodology.row_dimensions[row[0].row].height = 36

    methodology.freeze_panes = "A2"

    methodology.sheet_view.showGridLines = False

    workbook.save(REPORT_PATH)

    print("\nReport generated successfully.")

    print(f"Report path: {REPORT_PATH}")

    print(f"Worksheets: {len(workbook.sheetnames)}")

    for sheet in workbook:

        print(
            f"  - {sheet.title}: "
            f"{sheet.max_row} rows"
        )

    print(
        f"\nFile size: "
        f"{REPORT_PATH.stat().st_size / 1024:.2f} KB"
    )

    print("Excel WBR generation completed.")


if __name__ == "__main__":
    main()
