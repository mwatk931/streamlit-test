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
    "latitude",
    "longitude",
    "parcel_weight_kg",
    "distance_km",
    "estimated_minutes",
    "actual_minutes",
    "attempts",
    "delivery_cost",
)

STATUS_NAMES = ("Delivered", "Failed", "Late", "Cancelled")
STATISTIC_COLUMNS = (
    "parcel_weight_kg",
    "distance_km",
    "estimated_minutes",
    "actual_minutes",
    "attempts",
    "delivery_cost",
)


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


def filter_records(
    records,
    statuses,
    priorities,
    locations,
    customers,
    depots,
    drivers,
    vehicles,
    start_date,
    end_date,
):
    """Keep records that match every selected filter."""
    matching_records = []

    for record in records:
        if statuses and record["status"] not in statuses:
            continue
        if priorities and record["priority"] not in priorities:
            continue
        if locations and record["location_id"] not in locations:
            continue
        if customers and record["customer_id"] not in customers:
            continue
        if depots and record["depot_id"] not in depots:
            continue
        if drivers and record["driver_id"] not in drivers:
            continue
        if vehicles and record["vehicle_id"] not in vehicles:
            continue
        if record["date"] < start_date or record["date"] > end_date:
            continue

        matching_records.append(record)

    return matching_records


def get_date_range(date_choice, first_date, last_date, custom_dates):
    """Turn a date preset or custom range into start and end dates."""
    if date_choice == "Last 7 days of data":
        start_date = max(first_date, last_date - timedelta(days=6))
        return start_date, last_date

    if date_choice == "Last 30 days of data":
        start_date = max(first_date, last_date - timedelta(days=29))
        return start_date, last_date

    if date_choice == "Custom range":
        if isinstance(custom_dates, tuple) and len(custom_dates) == 2:
            return custom_dates
        return custom_dates, custom_dates

    return first_date, last_date


def insertion_sort_values(values):
    """Sort a copy of numbers from smallest to largest."""
    sorted_values = values.copy()

    for current_index in range(1, len(sorted_values)):
        current_value = sorted_values[current_index]
        position = current_index - 1

        # Move larger numbers right until the current number fits.
        while position >= 0 and sorted_values[position] > current_value:
            sorted_values[position + 1] = sorted_values[position]
            position -= 1

        sorted_values[position + 1] = current_value

    return sorted_values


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

    sorted_values = insertion_sort_values(values)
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

    smallest = values[0]
    largest = values[0]
    for value in values[1:]:
        if value < smallest:
            smallest = value
        if value > largest:
            largest = value

    return {
        "Count": len(values),
        "Mean": calculate_mean(values),
        "Median": calculate_median(values),
        "Mode": calculate_modes(values),
        "Minimum": smallest,
        "Maximum": largest,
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


def get_group_name(record, group_choice):
    """Choose which value to use when grouping one delivery."""
    if group_choice == "Priority":
        return record["priority"]
    if group_choice == "Location ID":
        return record["location_id"]

    return make_weight_band(record["parcel_weight_kg"])


def make_outcome_comparison(records, group_choice):
    """Count statuses and calculate shares within each selected group."""
    grouped_counts = {}
    statuses = list(STATUS_NAMES)

    for record in records:
        if record["status"] not in statuses:
            statuses.append(record["status"])

        group_name = get_group_name(record, group_choice)
        if group_name not in grouped_counts:
            grouped_counts[group_name] = {}

        status_counts = grouped_counts[group_name]
        status_counts[record["status"]] = status_counts.get(record["status"], 0) + 1

    statuses.sort()
    comparison_rows = []
    for group_name in sorted(grouped_counts):
        status_counts = grouped_counts[group_name]
        group_total = 0
        for count in status_counts.values():
            group_total += count

        result_row = {"Group": group_name, "Deliveries": group_total}

        for status in statuses:
            status_count = status_counts.get(status, 0)
            result_row[status] = status_count
            result_row[f"{status} %"] = round(
                (status_count / group_total) * 100, 1
            )

        comparison_rows.append(result_row)

    return comparison_rows


def make_status_chart_data(records):
    """Prepare status totals in the simple shape Streamlit's chart uses."""
    counts = count_statuses(records)
    chart_rows = []

    for status in sorted(counts):
        chart_rows.append({"Status": status, "Deliveries": counts[status]})

    return chart_rows


def make_summary_chart_data(comparison_rows, status):
    """Prepare one outcome's percentage by group for a bar chart."""
    chart_rows = []
    percentage_column = f"{status} %"

    for row in comparison_rows:
        chart_rows.append(
            {
                "Group": row["Group"],
                "Share (%)": row[percentage_column],
            }
        )

    return chart_rows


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


def find_pattern_extremes(comparison_rows, status):
    """Find the groups with the highest and lowest share of one status."""
    if not comparison_rows:
        return None, None

    percentage_column = f"{status} %"
    highest = comparison_rows[0]
    lowest = comparison_rows[0]

    for row in comparison_rows[1:]:
        if row[percentage_column] > highest[percentage_column]:
            highest = row
        if row[percentage_column] < lowest[percentage_column]:
            lowest = row

    return highest, lowest


def show_dashboard_summary(records, matching_records):
    """Keep the main dashboard metrics visible above each selected section."""
    status_counts = count_statuses(matching_records)
    metric_columns = st.columns(4)
    metric_columns[0].metric("Loaded deliveries", f"{len(records):,}")
    metric_columns[1].metric("Deliveries in view", f"{len(matching_records):,}")

    if matching_records:
        delivered = status_counts.get("Delivered", 0)
        late = status_counts.get("Late", 0)
        delivered_share = delivered / len(matching_records) * 100
        late_share = late / len(matching_records) * 100
        metric_columns[2].metric(
            "Delivered", f"{delivered:,} ({delivered_share:.1f}%)"
        )
        metric_columns[3].metric("Late", f"{late:,} ({late_share:.1f}%)")
    else:
        metric_columns[2].metric("Delivered", "No matches")
        metric_columns[3].metric("Late", "No matches")


def show_overview(records, matching_records):
    """Display the record count and outcome totals."""
    st.header("Overview")
    st.write(
        "Use the sidebar to choose a section and filter the delivery records."
    )

    st.subheader("Status totals for the current selection")
    if not matching_records:
        st.info("The current filters do not match any delivery records.")
        return

    status_counts = count_statuses(matching_records)
    columns = st.columns(max(1, len(status_counts)))
    for index, status in enumerate(sorted(status_counts)):
        columns[index].metric(status, f"{status_counts[status]:,}")

    chart = make_horizontal_bar_chart(
        make_status_chart_data(matching_records),
        category_field="Status",
        value_field="Deliveries",
        title="Delivery outcomes",
        bar_color="#2878c7",
    )
    st.altair_chart(chart, use_container_width=True, theme=None)
    st.caption(
        "Status categories are shown separately; Late, Failed, and Cancelled "
        "are not combined. The scale starts at zero and automatically leaves "
        "space above the largest count."
    )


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
        "Choose a numeric field",
        options=STATISTIC_COLUMNS,
        format_func=format_column_name,
    )
    direction = st.radio("Ranking", ("Top 10", "Bottom 10"), horizontal=True)
    numeric_values = [record[numeric_column] for record in matching_records]
    summary = get_summary(numeric_values)

    st.subheader("Summary statistics")
    st.write(f"Records used: **{summary['Count']:,}**")
    st.write(f"Mean: **{summary['Mean']:.2f}**")
    st.write(f"Median: **{summary['Median']:.2f}**")
    if summary["Mode"]:
        mode_text = ", ".join(f"{mode:g}" for mode in summary["Mode"])
    else:
        mode_text = "No repeated value"
    st.write(f"Mode: **{mode_text}**")
    st.write(f"Minimum: **{summary['Minimum']:g}**")
    st.write(f"Maximum: **{summary['Maximum']:g}**")

    st.subheader(f"{direction} by {format_column_name(numeric_column)}")
    ranked_records = insertion_sort_records(
        matching_records,
        numeric_column,
        descending=(direction == "Top 10"),
    )

    useful_columns = (
        "delivery_id",
        "date",
        "location_id",
        "status",
        numeric_column,
    )
    ranking_rows = []
    for record in ranked_records[:10]:
        ranking_row = {}
        for column in useful_columns:
            ranking_row[format_column_name(column)] = record[column]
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
            st.error(
                "Pandas is not installed. Install it with "
                "`py -m pip install pandas` to run this independent check."
            )
        else:
            pandas_mean = float(pd.Series(numeric_values).mean())
            difference = abs(summary["Mean"] - pandas_mean)
            if difference < 0.000000001:
                st.success(
                    f"Check passed: this function gives {summary['Mean']:.6f}; "
                    f"Pandas gives {pandas_mean:.6f}."
                )
            else:
                st.error(
                    f"Check failed: this function gives {summary['Mean']:.6f}; "
                    f"Pandas gives {pandas_mean:.6f}."
                )


def show_patterns(matching_records):
    """Compare outcome counts and percentages across delivery groups."""
    st.header("Patterns")
    if not matching_records:
        st.info("There are no matching records to compare.")
        return

    group_choice = st.selectbox(
        "Compare outcomes by",
        ("Priority", "Location ID", "Parcel weight band"),
    )
    comparison_rows = make_outcome_comparison(matching_records, group_choice)
    if not comparison_rows:
        st.info("There are no groups to display.")
        return

    statuses = get_options(matching_records, "status")
    selected_status = st.selectbox("Show this status in the chart", statuses)
    chart_rows = make_summary_chart_data(comparison_rows, selected_status)

    chart = make_horizontal_bar_chart(
        chart_rows,
        category_field="Group",
        value_field="Share (%)",
        title=f"{selected_status} share by {group_choice.lower()}",
        bar_color="#2e8b57",
        upper_limit=100,
    )
    st.altair_chart(chart, use_container_width=True, theme=None)
    st.caption(
        f"Bars show the share of each group's deliveries marked "
        f"{selected_status}. Shares use that group's total as the denominator. "
        "The scale starts at zero and auto-adjusts above the largest share."
    )

    highest, lowest = find_pattern_extremes(comparison_rows, selected_status)
    st.subheader("What stands out")
    rate_column = selected_status + " %"
    highest_rate = highest[rate_column]
    lowest_rate = lowest[rate_column]

    if highest["Group"] == lowest["Group"]:
        st.info(
            f"{highest['Group']} has the only displayed group share: "
            f"{highest_rate:.1f}%."
        )
    elif highest_rate == lowest_rate:
        st.info(
            f"All displayed groups have the same {selected_status} share "
            f"({highest_rate:.1f}%)."
        )
    else:
        high_column, low_column = st.columns(2)
        high_column.metric(
            "Highest share",
            highest["Group"],
            f"{highest_rate:.1f}% of "
            f"{highest['Deliveries']} deliveries",
        )
        low_column.metric(
            "Lowest share",
            lowest["Group"],
            f"{lowest_rate:.1f}% of "
            f"{lowest['Deliveries']} deliveries",
        )

    st.dataframe(comparison_rows, width="stretch", hide_index=True)
    st.info(
        "These are descriptive patterns in this dataset. They do not show "
        "that a group or characteristic caused an outcome. Check group sizes "
        "before interpreting a percentage."
    )

    if group_choice == "Parcel weight band":
        st.caption(
            "Weight groups are: under 5 kg, 5 to under 10 kg, "
            "10 to under 15 kg, and 15 kg or more."
        )


def show_help():
    """Explain how to use the app and how it treats the supplied data."""
    st.header("Help and data notes")
    st.markdown(
        """
        - Choose a section from the sidebar and use its filters. An empty
          multi-select means all values for that filter.
        - Customer, depot, driver, and vehicle filters work the same way.
        - Date presets use the latest date found in the CSV; the custom option
          lets you choose a date range.
        - The same filters apply to the overview, table, statistics, rankings,
          and pattern comparisons.
        - Mean, median, mode, minimum, and maximum are calculated with functions
          written for this app. The ranking uses an insertion-sort function.
        - The Pandas button is an independent check of the selected mean; Pandas
          is not used for the app's normal calculations.
        - Location values are IDs, not location names.
        - A zero in `actual_minutes` is kept as supplied. The app does not guess
          whether it means a missing value.
        - Outcome comparisons are descriptive and do not prove cause and effect.
        """
    )


def make_sidebar(records):
    """Show the page selector and return the user's filter choices."""
    st.sidebar.title("Delivery Performance Explorer")

    page = st.sidebar.radio(
        "Choose a section",
        ("Overview", "Explore records", "Statistics and rankings", "Patterns", "Help"),
    )

    status_options = get_options(records, "status")
    priority_options = get_options(records, "priority")
    location_options = get_options(records, "location_id")
    customer_options = get_options(records, "customer_id")
    depot_options = get_options(records, "depot_id")
    driver_options = get_options(records, "driver_id")
    vehicle_options = get_options(records, "vehicle_id")
    first_date = min(record["date"] for record in records)
    last_date = max(record["date"] for record in records)

    default_values = {
        "filter_statuses": [],
        "filter_priorities": [],
        "filter_locations": [],
        "filter_customers": [],
        "filter_depots": [],
        "filter_drivers": [],
        "filter_vehicles": [],
        "filter_date_choice": "All dates",
        "filter_custom_dates": (first_date, last_date),
    }

    with st.sidebar.expander("Filters", expanded=False):
        for key, default_value in default_values.items():
            if key not in st.session_state:
                st.session_state[key] = default_value

        if st.button("Reset filters"):
            # Empty choices mean that this filter does not narrow the data.
            for key, default_value in default_values.items():
                st.session_state[key] = default_value
            st.rerun()

        selected_statuses = st.multiselect(
            "Status", status_options, key="filter_statuses"
        )
        selected_priorities = st.multiselect(
            "Priority", priority_options, key="filter_priorities"
        )
        selected_locations = st.multiselect(
            "Location ID", location_options, key="filter_locations"
        )
        selected_customers = st.multiselect(
            "Customer ID", customer_options, key="filter_customers"
        )
        selected_depots = st.multiselect(
            "Depot ID", depot_options, key="filter_depots"
        )
        selected_drivers = st.multiselect(
            "Driver ID", driver_options, key="filter_drivers"
        )
        selected_vehicles = st.multiselect(
            "Vehicle ID", vehicle_options, key="filter_vehicles"
        )
        date_choice = st.selectbox(
            "Date range",
            (
                "All dates",
                "Last 7 days of data",
                "Last 30 days of data",
                "Custom range",
            ),
            key="filter_date_choice",
        )

        if date_choice == "Custom range":
            custom_dates = st.date_input(
                "Choose dates",
                min_value=first_date,
                max_value=last_date,
                key="filter_custom_dates",
            )
        else:
            custom_dates = st.session_state["filter_custom_dates"]

        start_date, end_date = get_date_range(
            date_choice, first_date, last_date, custom_dates
        )
        st.caption(
            "Empty selections include all values for that filter. Use Reset "
            "filters to clear every selection."
        )

    return (
        page,
        selected_statuses,
        selected_priorities,
        selected_locations,
        selected_customers,
        selected_depots,
        selected_drivers,
        selected_vehicles,
        start_date,
        end_date,
    )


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
        st.info(
            "Check that deliveries.csv is beside main_test.py and that its "
            "columns and values are valid."
        )
        return

    (
        page,
        selected_statuses,
        selected_priorities,
        selected_locations,
        selected_customers,
        selected_depots,
        selected_drivers,
        selected_vehicles,
        start_date,
        end_date,
    ) = make_sidebar(records)

    matching_records = filter_records(
        records,
        selected_statuses,
        selected_priorities,
        selected_locations,
        selected_customers,
        selected_depots,
        selected_drivers,
        selected_vehicles,
        start_date,
        end_date,
    )

    show_dashboard_summary(records, matching_records)
    st.divider()

    if page == "Overview":
        show_overview(records, matching_records)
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
