"""A small procedural dashboard for exploring delivery records."""

import csv
import logging
import math
from datetime import date, timedelta
from pathlib import Path

import altair as alt
import streamlit as st

DATA_FILE = Path(__file__).resolve().with_name("deliveries.csv")

REQUIRED_COLUMNS = (
    "delivery_id",
    "date",
    "location_id",
    "priority",
    "parcel_weight_kg",
    "distance_km",
    "estimated_minutes",
    "actual_minutes",
    "status",
    "attempts",
    "delivery_cost",
)

NUMERIC_COLUMNS = (
    "parcel_weight_kg",
    "distance_km",
    "estimated_minutes",
    "actual_minutes",
    "attempts",
    "delivery_cost",
)

FILTER_FIELDS = (
    ("status", "Status"),
    ("priority", "Priority"),
    ("location_id", "Location ID"),
    ("customer_id", "Customer ID"),
    ("depot_id", "Depot ID"),
    ("driver_id", "Driver ID"),
    ("vehicle_id", "Vehicle ID"),
)
STATISTIC_COLUMNS = NUMERIC_COLUMNS

def check_headers(headers):
    """Make sure the CSV has the columns this app needs."""
    if headers is None:
        raise ValueError("The CSV is empty or has no header row.")

    if len(headers) != len(set(headers)):
        raise ValueError("The CSV has duplicate column names.")

    missing_columns = []
    for column in REQUIRED_COLUMNS + NUMERIC_COLUMNS:
        if column not in headers and column not in missing_columns:
            missing_columns.append(column)

    if missing_columns:
        raise ValueError("Missing required columns: " + ", ".join(missing_columns))

def prepare_record(csv_row, line_number):
    """Clean one row and convert its date and number values."""
    if None in csv_row:
        raise ValueError(f"Line {line_number} has too many values.")

    record = {}
    for column, value in csv_row.items():
        if value is None:
            raise ValueError(f"Line {line_number} is missing {column}.")
        record[column] = value.strip()

    for column in REQUIRED_COLUMNS:
        if record[column] == "":
            raise ValueError(f"Line {line_number} has a blank {column}.")

    try:
        record["date"] = date.fromisoformat(record["date"])
    except ValueError as error:
        raise ValueError(f"Line {line_number} has an invalid date.") from error

    for column in NUMERIC_COLUMNS:
        try:
            number = float(record[column])
        except ValueError as error:
            raise ValueError(
                f"Line {line_number} has a non-numeric {column} value."
            ) from error

        if not math.isfinite(number):
            raise ValueError(f"Line {line_number} has an invalid {column} value.")
        record[column] = number

    return record

def load_data(file_path=DATA_FILE):
    """Read the CSV file and return its delivery records."""
    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            check_headers(reader.fieldnames)

            records = []
            for line_number, csv_row in enumerate(reader, start=2):
                record = prepare_record(csv_row, line_number)
                records.append(record)

    except OSError as error:
        raise ValueError(f"Could not open the data file: {error}") from error
    except (UnicodeError, csv.Error) as error:
        raise ValueError(f"Could not read the CSV file: {error}") from error

    if not records:
        raise ValueError("The CSV has a header, but no delivery records.")

    return records

def count_statuses(records):
    """Return how many records have each status."""
    counts = {}

    for record in records:
        status = record["status"]
        counts[status] = counts.get(status, 0) + 1

    return counts

def get_options(records, column):
    """Return the sorted unique values from one CSV column."""
    values = set()
    for record in records:
        values.add(record[column])

    return sorted(values)

def filter_records(records, filters, start_date, end_date):
    """Keep rows that match the selected filters and date range."""
    matching_records = []

    for record in records:
        matches_filters = True
        for column, selected_values in filters.items():
            if selected_values and record[column] not in selected_values:
                matches_filters = False
                break

        if not matches_filters:
            continue
        if record["date"] < start_date or record["date"] > end_date:
            continue

        matching_records.append(record)

    return matching_records

def get_date_range(date_choice, first_date, last_date, custom_dates):
    """Turn a date preset or custom range into start and end dates."""
    if date_choice == "Last 7 days":
        start_date = max(first_date, last_date - timedelta(days=6))
        return start_date, last_date

    if date_choice == "Last 30 days":
        start_date = max(first_date, last_date - timedelta(days=29))
        return start_date, last_date

    if date_choice == "Custom range":
        if isinstance(custom_dates, tuple) and len(custom_dates) == 2:
            return custom_dates
        return custom_dates, custom_dates

    return first_date, last_date

def calculate_mean(values):
    """Calculate the arithmetic mean using a loop."""
    if not values:
        raise ValueError("There are no numbers to average.")

    total = 0
    for value in values:
        total += value

    return total / len(values)

def calculate_median(values):
    """Find the middle value, or average the two middle values."""
    if not values:
        raise ValueError("There are no numbers to find a median for.")

    sorted_values = sorted(values)
    middle = len(sorted_values) // 2

    if len(sorted_values) % 2 == 1:
        return sorted_values[middle]

    return (sorted_values[middle - 1] + sorted_values[middle]) / 2

def calculate_modes(values):
    """Return every value tied for the most common value."""
    if not values:
        raise ValueError("There are no numbers to find a mode for.")

    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1

    highest_count = max(counts.values())
    if highest_count == 1:
        return []

    modes = []
    for value, count in counts.items():
        if count == highest_count:
            modes.append(value)

    return modes

def get_summary(values):
    """Calculate the count, mean, median, mode, minimum, and maximum."""
    if not values:
        raise ValueError("There are no values to summarize.")

    return {
        "Count": len(values),
        "Mean": calculate_mean(values),
        "Median": calculate_median(values),
        "Mode": calculate_modes(values),
        "Minimum": min(values),
        "Maximum": max(values),
    }

def insertion_sort_records(records, numeric_column, descending=False):
    """Sort delivery rows by a number, keeping tied rows in their old order."""
    sorted_records = records.copy()

    for current_index in range(1, len(sorted_records)):
        current_record = sorted_records[current_index]
        current_value = current_record[numeric_column]
        position = current_index - 1

        # Make room for this record by moving records with smaller/larger
        # values to the right.
        while position >= 0:
            previous_value = sorted_records[position][numeric_column]
            if descending:
                should_move = previous_value < current_value
            else:
                should_move = previous_value > current_value

            if not should_move:
                break

            sorted_records[position + 1] = sorted_records[position]
            position -= 1

        sorted_records[position + 1] = current_record

    return sorted_records

def make_weight_band(weight):
    """Put a parcel weight into one of the displayed weight groups."""
    if weight < 5:
        return "Under 5 kg"
    if weight < 10:
        return "5 to under 10 kg"
    if weight < 15:
        return "10 to under 15 kg"
    return "15 kg or more"

def make_outcome_comparison(records, group_choice):
    """Count statuses and calculate shares within each selected group."""
    grouped_counts = {}
    statuses = get_options(records, "status")
    for record in records:
        if group_choice == "Priority":
            group_name = record["priority"]
        elif group_choice == "Location ID":
            group_name = record["location_id"]
        else:
            group_name = make_weight_band(record["parcel_weight_kg"])

        if group_name not in grouped_counts:
            grouped_counts[group_name] = {}
        status_counts = grouped_counts[group_name]
        status_counts[record["status"]] = status_counts.get(record["status"], 0) + 1

    comparison_rows = []
    for group_name in sorted(grouped_counts):
        status_counts = grouped_counts[group_name]
        group_total = sum(status_counts.values())
        result_row = {"Group": group_name, "Deliveries": group_total}
        for status in statuses:
            status_count = status_counts.get(status, 0)
            result_row[status] = status_count
            result_row[status + " %"] = round(status_count / group_total * 100, 1)
        comparison_rows.append(result_row)
    return comparison_rows

def make_horizontal_bar_chart(
    rows,
    category_field,
    value_field,
    title,
    bar_color,
    upper_limit=None,
):
    """Make a bar chart and set its scale from zero to above the largest value."""
    largest_value = 0
    for row in rows:
        if row[value_field] > largest_value:
            largest_value = row[value_field]

    axis_max = math.ceil(largest_value * 1.08)
    if axis_max == 0:
        axis_max = 1
    if upper_limit is not None and axis_max > upper_limit:
        axis_max = upper_limit

    chart = alt.Chart(alt.Data(values=rows)).mark_bar(color=bar_color).encode(
        x=alt.X(
            f"{value_field}:Q",
            scale=alt.Scale(domain=[0, axis_max], nice=False),
        ),
        y=alt.Y(
            f"{category_field}:N",
            sort=alt.SortField(field=value_field, order="descending"),
        ),
    )

    chart = chart.properties(title=title, height=max(220, len(rows) * 32))
    return chart.configure(
        background="#0b1f33",
        axis=alt.Axis(
            labelColor="#dce8f3",
            titleColor="#e6edf7",
            gridColor="#29465f",
        ),
        title=alt.TitleConfig(color="#f1f5f9", anchor="start"),
        view=alt.ViewConfig(stroke=None),
    )

def show_overview(matching_records):
    """Display the record count and outcome totals."""
    st.header("Overview")
    st.subheader("Status totals for the current selection")
    if not matching_records:
        st.info("The current filters do not match any delivery records.")
        return

    status_counts = count_statuses(matching_records)
    columns = st.columns(max(1, len(status_counts)))
    for index, status in enumerate(sorted(status_counts)):
        columns[index].metric(status, f"{status_counts[status]:,}")

    chart_rows = []
    for status, count in status_counts.items():
        chart_rows.append({"Status": status, "Deliveries": count})

    chart = make_horizontal_bar_chart(
        chart_rows,
        category_field="Status",
        value_field="Deliveries",
        title="Delivery outcomes",
        bar_color="#2878c7",
    )
    st.altair_chart(chart, use_container_width=True, theme=None)
    st.caption("Statuses stay separate; the scale starts at zero and adds space above the largest count.")

def show_record_explorer(matching_records):
    """Show the rows that pass the sidebar filters."""
    st.header("Explore records")
    st.write(f"Found **{len(matching_records):,}** matching records.")

    if not matching_records:
        st.info("Try changing one or more filters in the sidebar.")
        return

    st.dataframe(matching_records, width="stretch", hide_index=True)

def format_column_name(column):
    """Make a CSV column name easier to read in the interface."""
    return column.replace("_", " ").title()

def show_statistics(matching_records):
    """Show hand-calculated statistics and a top or bottom ten ranking."""
    st.header("Statistics and rankings")
    if not matching_records:
        st.info("There are no matching records to analyse.")
        return

    numeric_column = st.selectbox(
        "Choose a numeric field", STATISTIC_COLUMNS, format_func=format_column_name
    )
    direction = st.radio("Ranking", ("Top 10", "Bottom 10"), horizontal=True)
    numeric_values = [record[numeric_column] for record in matching_records]
    summary = get_summary(numeric_values)

    st.subheader("Summary statistics")
    mode_text = ", ".join(f"{mode:g}" for mode in summary["Mode"])
    st.write(
        f"Count: {summary['Count']:,} | Mean: {summary['Mean']:.2f} | "
        f"Median: {summary['Median']:.2f}"
    )
    st.write(
        f"Mode: {mode_text or 'No repeated value'} | "
        f"Min: {summary['Minimum']:g} | Max: {summary['Maximum']:g}"
    )

    st.subheader(f"{direction} by {format_column_name(numeric_column)}")
    ranked_records = insertion_sort_records(
        matching_records, numeric_column, direction == "Top 10"
    )
    ranking_rows = []
    for record in ranked_records[:10]:
        ranking_row = {
            "Delivery ID": record["delivery_id"],
            "Date": record["date"],
            "Location ID": record["location_id"],
            "Status": record["status"],
        }
        ranking_row[format_column_name(numeric_column)] = record[numeric_column]
        ranking_rows.append(ranking_row)

    st.dataframe(ranking_rows, width="stretch", hide_index=True)
    st.caption(
        "Ties keep the original CSV order. If fewer than 10 records match, "
        "all matching records are shown."
    )

    if st.button("Verify this mean with Pandas"):
        try:
            import pandas as pd
        except ImportError:
            st.error("Install Pandas with `py -m pip install pandas` to check the mean.")
            return

        pandas_mean = float(pd.Series(numeric_values).mean())
        if abs(summary["Mean"] - pandas_mean) < 0.000000001:
            st.success(f"Both methods give a mean of {pandas_mean:.6f}.")
        else:
            st.error(
                f"The app gives {summary['Mean']:.6f}; Pandas gives "
                f"{pandas_mean:.6f}."
            )

def show_patterns(matching_records):
    """Compare outcome counts and percentages across delivery groups."""
    st.header("Patterns")
    if not matching_records:
        st.info("There are no matching records to compare.")
        return

    group_choice = st.selectbox("Compare outcomes by", (
        "Priority", "Location ID", "Parcel weight band"
    ))
    comparison_rows = make_outcome_comparison(matching_records, group_choice)
    statuses = get_options(matching_records, "status")
    selected_status = st.selectbox("Show this status in the chart", statuses)
    percentage_column = selected_status + " %"
    chart_rows = []
    for row in comparison_rows:
        chart_rows.append({"Group": row["Group"], "Share (%)": row[percentage_column]})

    chart = make_horizontal_bar_chart(
        chart_rows, "Group", "Share (%)",
        f"{selected_status} share by {group_choice.lower()}", "#2e8b57", 100
    )
    st.altair_chart(chart, use_container_width=True, theme=None)
    st.caption(
        f"Bars show the share of each group's deliveries marked {selected_status}. "
        "The scale starts at zero."
    )

    highest = comparison_rows[0]
    lowest = comparison_rows[0]
    for row in comparison_rows:
        if row[percentage_column] > highest[percentage_column]:
            highest = row
        if row[percentage_column] < lowest[percentage_column]:
            lowest = row

    st.subheader("What stands out")
    if highest["Group"] == lowest["Group"]:
        st.write(f"Only group: **{highest['Group']}**.")
    else:
        st.write(
            f"Highest: **{highest['Group']}** "
            f"({highest[percentage_column]:.1f}%, {highest['Deliveries']} records)."
        )
        st.write(
            f"Lowest: **{lowest['Group']}** "
            f"({lowest[percentage_column]:.1f}%, {lowest['Deliveries']} records)."
        )
    st.dataframe(comparison_rows, width="stretch", hide_index=True)
    if group_choice == "Parcel weight band":
        st.caption("Weight groups: under 5, 5 to under 10, 10 to under 15, and 15+ kg.")
    st.info("These patterns describe the data; they do not prove causes.")

def show_help():
    """Explain how to use the app and how it treats the supplied data."""
    st.header("Help and data notes")
    st.write("Filters apply everywhere; an empty filter includes all values.")
    st.write("Date presets use the latest date in the CSV.")
    st.write("Statistics use app-written functions; patterns do not prove causes.")

def make_sidebar(records):
    """Show the page selector and return the user's filter choices."""
    st.sidebar.title("Delivery Performance Explorer")
    page = st.sidebar.radio(
        "Choose a section",
        ("Overview", "Explore records", "Statistics and rankings", "Patterns", "Help"),
    )
    first_date = min(record["date"] for record in records)
    last_date = max(record["date"] for record in records)

    with st.sidebar.expander("Filters", expanded=False):
        for column, label in FILTER_FIELDS:
            key = "filter_" + column
            if key not in st.session_state:
                st.session_state[key] = []
        if "date_choice" not in st.session_state:
            st.session_state["date_choice"] = "All dates"
        if "custom_dates" not in st.session_state:
            st.session_state["custom_dates"] = (first_date, last_date)

        if st.button("Reset filters"):
            for column, label in FILTER_FIELDS:
                st.session_state["filter_" + column] = []
            st.session_state["date_choice"] = "All dates"
            st.session_state["custom_dates"] = (first_date, last_date)
            st.rerun()

        filters = {}
        for column, label in FILTER_FIELDS:
            filters[column] = st.multiselect(
                label,
                get_options(records, column),
                key="filter_" + column,
            )

        date_choice = st.selectbox("Date range", (
            "All dates", "Last 7 days", "Last 30 days", "Custom range"
        ), key="date_choice")

        if date_choice == "Custom range":
            st.date_input(
                "Choose dates",
                min_value=first_date,
                max_value=last_date,
                key="custom_dates",
            )
        start_date, end_date = get_date_range(
            date_choice,
            first_date,
            last_date,
            st.session_state["custom_dates"],
        )
        st.caption("An empty filter includes all values. Reset clears all filters.")
    return page, filters, start_date, end_date

def main():
    """Load the records and show the selected part of the dashboard."""
    st.set_page_config(page_title="Delivery Performance Explorer", layout="wide")
    st.title("Delivery Performance Explorer")
    st.caption("A quick view of delivery outcomes, with filters and pattern clues.")

    try:
        records = load_data()
    except ValueError as error:
        logging.exception("The delivery data could not be loaded.")
        st.error(f"The delivery data could not be loaded: {error}")
        st.info("Check that deliveries.csv is beside main_test.py.")
        return

    page, filters, start_date, end_date = make_sidebar(records)
    matching_records = filter_records(records, filters, start_date, end_date)

    st.metric("Deliveries in current view", f"{len(matching_records):,} / {len(records):,}")
    st.divider()

    if page == "Overview":
        show_overview(matching_records)
    elif page == "Explore records":
        show_record_explorer(matching_records)
    elif page == "Statistics and rankings":
        show_statistics(matching_records)
    elif page == "Patterns":
        show_patterns(matching_records)
    else:
        show_help()

if __name__ == "__main__":
    main()
