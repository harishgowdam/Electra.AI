import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dcc, html

from generate_household import APPLIANCES, CSV_PATH

readings = pd.read_csv(CSV_PATH, parse_dates=["Date"], index_col="Date").sort_index()
years = readings.index.year.unique().tolist()
months = readings.index.strftime("%b").unique().tolist()
MINT, GOLD, CORAL = "#6de5c4", "#ffc179", "#ff877c"
COLORS = [MINT, GOLD, "#94baff", CORAL, "#c6a7f7", "#f3e9a1"]
PAGES = {
    "/": "Overview",
    "/appliances": "Appliances",
    "/forecast": "Forecast",
    "/devices": "Devices",
    "/alerts": "Alerts",
    "/data": "Readings",
}
app = Dash(__name__, title="Electra.AI | Household energy", update_title=None)


def with_history(frame):
    # Keep the preceding December for rolling calculations, not display or export.
    start, end = frame.index.min(), frame.index.max()
    return readings.loc[start - pd.Timedelta(days=30):end]


def forecast_for(frame):
    # Four prior matching weekdays only. No future values enter the baseline.
    history = with_history(frame)
    dates = pd.date_range(history.index.min(), frame.index.max() + pd.Timedelta(days=7))
    actual = history.Total_Consumption.reindex(dates)
    previous = pd.concat([actual.shift(7 * week) for week in range(1, 5)], axis=1)
    expected = previous.median(axis=1, skipna=False).round(2)
    return pd.DataFrame({"Actual": actual, "Forecast": expected,
                         "Excess": (actual - expected).round(2)}).rename_axis("Date").loc[frame.index.min():]


def spikes_for(frame, device):
    series = frame[device]
    history = series.shift(1).rolling(3 if device == "Washing Machine" else 30)
    std = history.std(ddof=0)
    scores = (series - history.mean()) / std.where(std > 0)
    return scores.loc[scores > 5]


def metric(label, value, unit, series, color):
    spark = go.Figure(go.Bar(x=list(range(len(series))), y=series, marker_color=color))
    spark.update_layout(
        margin=dict(l=0, r=0, t=0, b=0), bargap=0.35,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(visible=False), yaxis=dict(visible=False),
    )
    return html.Div([
        html.Div([html.Span(label), html.Strong([value, html.Small(unit)])]),
        dcc.Graph(figure=spark, responsive=True, className="spark", config={"staticPlot": True}),
    ], className="metric")


def table(frame):
    def cell(value):
        if isinstance(value, pd.Timestamp):
            return value.strftime("%d %b %Y")
        if isinstance(value, float):
            return f"{value:,.2f}"
        return str(value)

    return html.Div(html.Table([
        html.Thead(html.Tr([html.Th(name) for name in frame.columns])),
        html.Tbody([html.Tr([html.Td(cell(value)) for value in row])
                    for row in frame.itertuples(index=False, name=None)]),
    ]), className="table-wrap", tabIndex=0)


def choices(key, options, value):
    return dcc.RadioItems(id=key, options=options, value=value, className="choices")


app.layout = html.Div(id="overview", children=[
    dcc.Location(id="location", refresh=False),
    html.Header([
        dcc.Link([html.Span("E", className="mark"), "Electra.AI"], href="/", className="brand"),
        html.Nav([dcc.Link(name, href=path) for path, name in PAGES.items()]),
        html.Button("Export CSV", id="export"),
        dcc.Download(id="download"),
    ]),
    html.Main([
        html.Section([
            html.H1(id="heading"),
            choices("year", years, years[-1]),
            html.P(id="profile"),
        ], className="intro"),
        html.Div(id="metrics", className="metrics"),
        html.Div(choices("month", ["All year"] + months, "All year"), id="months", hidden=True),
        html.Div(choices("device", ["All"] + APPLIANCES, "All"), id="appliances", hidden=True),
        html.Section([
            html.H2(id="chart-title"),
            html.P(id="chart-note"),
            html.Div(dcc.Graph(id="timeseries", responsive=True, className="plot",
                              config={"displayModeBar": False, "scrollZoom": False}), id="chart"),
            html.Div(id="details"),
        ], id="analytics"),
    ]),
])


def add_line(fig, dates, values, name, color, width=2):
    fig.add_scatter(x=dates, y=values, name=name, mode="lines",
                    line=dict(color=color, width=width),
                    hovertemplate="%{y:,.2f} kWh<extra>" + name + "</extra>")


def add_flags(fig, series, name):
    fig.add_scatter(x=series.index, y=series, mode="markers", name=name,
                    marker=dict(color=CORAL, size=9, line=dict(width=1, color="white")),
                    hovertemplate="%{y:,.2f} kWh<extra>" + name + "</extra>")


def device_chart(fig, frame, selected):
    events = []
    history = with_history(frame)
    for device, color in zip(APPLIANCES, COLORS):
        if selected not in ("All", device):
            continue
        spikes = spikes_for(history, device).loc[frame.index.min():]
        add_line(fig, frame.index, frame[device], device, color)
        if not spikes.empty:
            add_flags(fig, frame.loc[spikes.index, device], device + " spike")
            fig.data[-1].showlegend = False
            fig.data[-1].legendgroup = fig.data[-2].legendgroup = device
            events.extend((date, device, frame.at[date, device], score)
                          for date, score in spikes.items())
    return pd.DataFrame(events, columns=["Date", "Appliance", "kWh", "Z-score"]).sort_values(
        "Date", ascending=False)


def frame_for(year, month="All year"):
    data = readings.loc[readings.index.year == year]
    if month in months:
        return data.loc[data.index.strftime("%b") == month]
    return data


def forecast_alerts(projection):
    return projection.loc[projection.Excess >= 15].sort_index(ascending=False)


@app.callback(Output("download", "data"), Input("export", "n_clicks"),
              State("location", "pathname"), State("year", "value"),
              State("month", "value"), State("device", "value"), prevent_initial_call=True)
def export_csv(_, path, year, month, device):
    frame = frame_for(year)
    name = "readings"
    if path == "/alerts":
        report = forecast_alerts(forecast_for(frame)).reset_index()
        name = "alerts"
    elif path == "/forecast":
        report = forecast_for(frame).reset_index()
        name = "forecast"
    elif path == "/devices":
        report = device_chart(go.Figure(), frame, device)
        name = "spikes"
    else:
        if path in ("/data", "/appliances"):
            frame = frame_for(year, month)
        report = frame.reset_index()
    return dcc.send_data_frame(report.to_csv, f"household-synthetic-{year}-{name}.csv", index=False)


@app.callback(
    Output("heading", "children"), Output("profile", "children"), Output("metrics", "children"),
    Output("timeseries", "figure"), Output("chart-title", "children"), Output("chart-note", "children"),
    Output("details", "children"), Output("chart", "hidden"), Output("months", "hidden"),
    Output("appliances", "hidden"), Output("overview", "className"),
    Input("location", "pathname"), Input("year", "value"), Input("month", "value"),
    Input("device", "value"),
)
def render(path, year, month, device):
    if path not in PAGES:
        path = "/"
    filtered = path in ("/appliances", "/data")
    frame = frame_for(year, month if filtered else "All year")
    daily = frame.Total_Consumption
    profile = frame.iloc[0]
    subtitle = (f"{profile.Residents} residents | {profile.AC_Units} AC units | "
                f"{daily.index.min():%d %b} - {daily.index.max():%d %b %Y}")
    heading = "Household energy overview" if path == "/" else PAGES[path]
    fig = go.Figure()
    details = None
    metrics = []
    if path == "/appliances":
        totals = frame[APPLIANCES].sum()
        shares = totals / totals.sum() * 100
        title = "Appliance share"
        note = f"{totals.idxmax()} accounts for {shares.max():.1f}% of {daily.sum():,.2f} kWh."
        fig.add_pie(labels=APPLIANCES, values=totals, sort=False, hole=0.60,
                    marker=dict(colors=COLORS, line=dict(width=2, color="#181819")),
                    textposition="inside", textinfo="percent", textfont_color="#131315",
                    hovertemplate="%{label}: %{value:.2f} kWh<extra></extra>")
        fig.update_layout(uniformtext=dict(minsize=11, mode="hide"))
        details = table(pd.DataFrame({"Appliance": totals.index, "kWh": totals, "Share (%)": shares}))
    elif path == "/forecast":
        projection = forecast_for(frame)
        alerts = forecast_alerts(projection)
        future = projection.tail(7)
        title = "Next seven days"
        note = (f"{future.Forecast.sum():.2f} kWh projected for {future.index.min():%d %b %Y} "
                f"to {future.index.max():%d %b %Y}. Baseline: median of the last four matching weekdays.")
        recent = projection.tail(63)
        add_line(fig, recent.index, recent.Actual, "Recorded", MINT)
        add_line(fig, recent.index, recent.Forecast, "Forecast", GOLD)
        add_flags(fig, alerts.loc[alerts.index >= recent.index.min(), "Actual"], "Excess use")
        details = table(future[["Forecast"]].rename(columns={"Forecast": "Forecast (kWh)"}).reset_index())
    elif path == "/devices":
        events = device_chart(fig, frame, device)
        title = "Device anomalies"
        note = f"{len(events)} readings with a rolling Z-score above 5. Spikes do not confirm a fault."
        details = table(events) if not events.empty else html.P("No spikes for this appliance.")
    elif path == "/alerts":
        alerts = forecast_alerts(forecast_for(frame))
        title = f"{len(alerts)} forecast alerts"
        note = "Days at least 15 kWh above the four-week baseline. All values in kWh."
        details = table(alerts.reset_index()) if len(alerts) else html.P("No alerts for this household.")
    elif path == "/data":
        title = f"{len(frame)} daily readings"
        note = f"{daily.sum():,.2f} kWh total. Simulated appliance readings in kWh, not utility records."
        details = table(frame[["Total_Consumption"] + APPLIANCES].rename(
            columns={"Total_Consumption": "Total"}).reset_index())
    else:
        alerts = forecast_alerts(forecast_for(frame))
        metrics = [
            metric("Total use", f"{daily.sum():,.1f}", "kWh", daily.resample("MS").sum(), MINT),
            metric("Daily average", f"{daily.mean():.1f}", "kWh", daily.resample("MS").mean(), GOLD),
            metric("Forecast alerts", str(len(alerts)), "", alerts.Excess.iloc[::-1], CORAL),
        ]
        title = "Daily consumption"
        note = f"{len(daily)} daily readings | Peak {daily.max():.2f} kWh on {daily.idxmax():%d %b}"
        add_line(fig, daily.index, daily, "Daily use", MINT, 1.5)
        fig.update_traces(fill="tozeroy", fillcolor="rgba(109,229,196,0.08)")
        add_line(fig, daily.index, daily.rolling(7).mean(), "7-day average", GOLD)
        details = dcc.Link("View forecast alerts", href="/alerts", className="more")

    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=16, t=12, b=8), font=dict(family="Segoe UI, sans-serif", color="#c8c6c8"),
        legend=dict(orientation="h", x=0, y=-0.15, yanchor="top"),
        hovermode="closest" if path == "/appliances" else "x unified",
        xaxis=dict(automargin=True, showgrid=False, tickformat="%d %b", nticks=6),
        yaxis=dict(automargin=True, gridcolor="#353337", zeroline=False, title="kWh"),
    )
    return (heading, subtitle, metrics, fig, title, note, details, path in ("/alerts", "/data"),
            not filtered, path != "/devices", path.strip("/") or "home")


if __name__ == "__main__":
    app.run(debug=False)
