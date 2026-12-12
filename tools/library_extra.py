"""Library entries the three projects use that the original Finance KB (Mar 2026) did not cover.
Written in the same blocks as the KB (formula / example / insight) so they read the same way."""


def card(formula_label="", formula="", vars_=(), body="", example_label="", steps=(), insight=""):
    out = f"<p>{body}</p>" if body else ""
    if formula:
        v = "".join(f'<div class="formula-var"><strong>{a}</strong> — {b}</div>' for a, b in vars_)
        out += (f'<div class="formula-block"><div class="formula-label">{formula_label}</div>'
                f'<div class="formula">{formula}</div>' + (f'<div class="formula-vars">{v}</div>' if v else "") + "</div>")
    if insight:
        out += f'<div class="insight-block"><div class="insight-icon">◆</div><div class="insight-text">{insight}</div></div>'
    if steps:
        s = "".join(f'<div class="example-step">{x}</div>' for x in steps)
        out += f'<div class="example-block"><div class="example-label">{example_label}</div><div class="example-steps">{s}</div></div>'
    return out


EXTRA = [
    # ------------------------------------------------------------ Equity Research Terminal
    dict(id="terminal-value-share", project="equity", title="Terminal Value Share",
         subtitle="How much of the answer comes from years you cannot see",
         html=card(body="A DCF has two parts: the cash flows you forecast year by year (usually 5 years) and the terminal "
                        "value, which stands for every year after that. The terminal value share tells you what percentage "
                        "of the whole enterprise value comes from that far-future lump.",
                   formula_label="Formula", formula="TV share = PV(Terminal value) ÷ Enterprise value",
                   insight="Above 75% means you are mostly valuing the far future. That is normal for steady companies, but "
                           "say it out loud: a small change in long-run growth or WACC will swing the answer.",
                   example_label="Example", steps=["PV of 5 years of FCF = 26", "PV of terminal value = 74",
                                                   "EV = 100 → TV share = <span class='result'>74%</span>"]),
         tags=["DCF", "Risk"]),
    dict(id="sensitivity-table", project="equity", title="Sensitivity Table",
         subtitle="Valuation is a range, not a point",
         html=card(body="A grid that re-runs the DCF for different WACC values (rows) and terminal growth rates (columns). "
                        "Each cell is the value per share you would get if that pair were true.",
                   insight="If neighbouring cells differ a lot, the valuation is fragile. That is a finding, not a failure. "
                           "Interviewers love the sentence: 'a one-point change in WACC moved value by X%'.",
                   example_label="How to read it", steps=["Middle cell = your base case",
                                                          "Up a row (lower WACC) → value rises",
                                                          "Right a column (higher growth) → value rises"]),
         tags=["DCF", "WACC", "Terminal growth"]),
    dict(id="football-field", project="equity", title="Football Field Chart",
         subtitle="All valuation methods on one ruler",
         html=card(body="Horizontal bars, one per method (DCF range, bear–bull scenarios, peer multiples), placed on the same "
                   "value-per-share axis, with a dashed line at today's price. Bankers use it to show where the methods "
                   "agree and where they don't.",
              insight="When the bars don't overlap the price line, ask which assumption explains the gap before "
                      "concluding the market is wrong."),
         tags=["Valuation", "Comps", "DCF"]),
    dict(id="reverse-dcf", project="equity", title="Reverse DCF",
         subtitle="What growth is the market already paying for?",
         html=card(body="Instead of choosing growth and computing a value, you start from today's share price and solve for "
                        "the growth rate that makes the DCF equal that price. The terminal uses a root-finder (Brent's method).",
                   formula_label="Solve for g", formula="DCF(g) − Price = 0",
                   insight="If the price implies 20% a year growth for a company growing 4%, the market is optimistic — or your "
                           "cash-flow base is unusually low. Check the base year first.",
                   example_label="Reading it", steps=["Implied growth 3% for a 4%-grower → price looks modest",
                                                      "Implied growth 25% → price needs heroic growth"]),
         tags=["DCF", "Market expectations"]),
    dict(id="moving-averages", project="equity", title="Moving Averages (SMA 50 / 200)",
         subtitle="The smoothed trend line on a price chart",
         html=card(body="A simple moving average is the average closing price of the last N days, recalculated every day. "
                        "The 50-day shows the medium-term trend, the 200-day the long-term trend.",
                   formula_label="Formula", formula="SMAₙ(t) = (Pₜ + Pₜ₋₁ + … + Pₜ₋ₙ₊₁) ÷ n",
                   insight="Price above a rising 200-day line = long-term uptrend. A 50-day crossing above the 200-day is "
                           "called a 'golden cross'. These are descriptive, not valuation — they say nothing about worth."),
         tags=["Charts", "Technical"]),
    dict(id="free-cash-flow-base", project="equity", title="Normalising Free Cash Flow",
         subtitle="Why the starting year matters so much",
         html=card(body="Every DCF grows from one base-year free cash flow. If that year had a one-off (a big tax payment, "
                        "a working-capital swing, an acquisition payment), every future year inherits the distortion.",
                   formula_label="Free cash flow", formula="FCF = Operating cash flow − Capital expenditure",
                   insight="Use an average of the last 3 years, or adjust the one-off out. The terminal has a "
                           "'3-year average' switch for exactly this."),
         tags=["FCF", "DCF"]),

    # ------------------------------------------------------------ Statement Analysis Engine
    dict(id="altman-z", project="statements", title="Altman Z-Score",
         subtitle="One number for 'how close to distress?'",
         html=card(body="Edward Altman (1968) combined five ratios into a single score that separated companies that went "
                        "bankrupt from those that didn't. Higher is safer.",
                   formula_label="Formula (public manufacturer)",
                   formula="Z = 1.2·WC/TA + 1.4·RE/TA + 3.3·EBIT/TA + 0.6·E/TL + 1.0·Sales/TA",
                   vars_=[("WC/TA", "working capital ÷ total assets (liquidity)"),
                          ("RE/TA", "retained earnings ÷ total assets (age & past profits)"),
                          ("EBIT/TA", "operating profit ÷ total assets (earning power)"),
                          ("E/TL", "equity ÷ total liabilities (cushion) — original uses MARKET equity; this app uses book"),
                          ("Sales/TA", "revenue ÷ total assets (asset use)")],
                   insight="Zones: above 3.0 safe, 1.8–3.0 grey, below 1.8 distress. It reacts slowly — the troubled sample "
                           "still scores 3.13 — which is why explicit red-flag rules exist. Don't use it on banks."),
         tags=["Credit", "Distress"]),
    dict(id="piotroski-f", project="statements", title="Piotroski F-Score",
         subtitle="Nine yes/no tests: is the business getting healthier?",
         html=card(body="Joseph Piotroski (2000) scored companies 0–9 by counting passed tests comparing this year with last year.",
                   example_label="The nine tests (1 point each)",
                   steps=["Profitability: ROA > 0 · operating cash flow > 0 · ROA improved · cash flow > net income",
                          "Leverage & liquidity: debt/assets fell · current ratio rose · no new shares issued",
                          "Efficiency: gross margin rose · asset turnover rose"],
                   insight="7–9 is strong, 0–3 is weak. It measures direction, not level: a great company having one flat "
                           "year can score low."),
         tags=["Quality", "Scoring"]),
    dict(id="cash-conversion", project="statements", title="Cash Conversion (Earnings Quality)",
         subtitle="Is profit turning into real cash?",
         html=card(body="Net income includes accruals — revenue booked but not yet collected, costs not yet paid. Operating cash "
                        "flow is what actually hit the bank.",
                   formula_label="Formula", formula="Cash conversion = Operating cash flow ÷ Net income",
                   insight="Below 0.8 in a year, or below 1.0 for several years, is the classic warning that profit is not "
                           "backed by cash. Innocent causes: fast growth tying cash up in inventory, a one-off tax payment.",
                   example_label="Example", steps=["Net income 70, operating cash flow 32",
                                                   "32 ÷ 70 = <span class='result'>0.45x</span> → flag"]),
         tags=["Earnings quality", "Cash flow"]),
    dict(id="dso-dio", project="statements", title="DSO & DIO (Days Ratios)",
         subtitle="How many days money is stuck in receivables and inventory",
         html=card(formula_label="Formulas", formula="DSO = Receivables ÷ Revenue × 365   ·   DIO = Inventory ÷ COGS × 365",
                   vars_=[("DSO", "days sales outstanding: how long customers take to pay"),
                          ("DIO", "days inventory outstanding: how long stock sits before it sells")],
                   insight="Revenue rising while DSO also jumps can mean sales are being booked before customers really pay "
                           "(channel stuffing). Rising DIO can mean slowing demand or obsolete stock."),
         tags=["Efficiency", "Working capital"]),
    dict(id="red-flag-rules", project="statements", title="Red-Flag Rules",
         subtitle="A warning is a rule you can state",
         html=card(body="The engine compares the latest year with the prior year (or a fixed threshold) and writes a sentence "
                        "when a rule fires: DSO up >15%, DIO up >20%, cash conversion <0.8, current ratio <1, interest "
                        "coverage <3x, gross margin down >3 points, FCF turned negative, receivables growing >1.25× revenue, "
                        "Altman Z <1.8, and any year where assets ≠ liabilities + equity.",
                   insight="Rules are heuristics, not verdicts. An acquisition or a seasonal business can trip them "
                           "innocently. A flag tells you which note in the annual report to read next."),
         tags=["Rules", "Screening"]),
    dict(id="growth-cagr", project="statements", title="YoY Growth & CAGR",
         subtitle="Two ways to measure growth",
         html=card(formula_label="Formulas", formula="YoY = Xₜ ÷ Xₜ₋₁ − 1     CAGR = (X_end ÷ X_start)^(1/years) − 1",
                   insight="CAGR smooths a bumpy path into one steady rate. It hides volatility, so always look at the "
                           "yearly numbers too.",
                   example_label="Example", steps=["Revenue 800 → 1,130 over 4 years",
                                                   "(1130/800)^(1/4) − 1 = <span class='result'>9.0%</span> a year"]),
         tags=["Growth"]),
    dict(id="balance-check", project="statements", title="The Balance Check",
         subtitle="Assets = Liabilities + Equity, every year",
         html=card(body="The first thing any reviewer tests. If a sheet doesn't balance, a number was mistyped, a row is "
                        "missing, or something (like minority interest) was left out. The engine refuses to run ratios on "
                        "a sheet that is off by more than 1%.",
                   insight="Real example from this project: Coca-Cola looked $2B off because Yahoo's 'total liabilities' "
                           "excludes minority interest. Adding it back fixed the gap."),
         tags=["Accounting", "Validation"]),

    # ------------------------------------------------------------ FP&A
    dict(id="what-is-fpa", project="fpa", title="What Is FP&A?",
         subtitle="Financial Planning & Analysis, in plain words",
         html=card(body="FP&A is the finance team that plans the company's money. Every year they build a budget "
                        "(what we expect to earn and spend), every month they compare it with what actually happened, "
                        "and they explain the gaps to managers so they can act.",
                   example_label="What the FP&A Engine in this app does",
                   steps=["1 · You set a few business levers: customers, growth, churn, price, costs",
                          "2 · It builds a 12-month profit plan (a P&L) from those levers",
                          "3 · It runs a bad, normal and good year (worst / base / best)",
                          "4 · It shows which lever moves profit most (tornado)",
                          "5 · It compares the plan with actual results and flags only the misses"],
                   insight="The point is not predicting one number. It's a model the business can argue about: "
                           "'if churn goes from 2% to 3%, we lose $X of profit'."),
         tags=["FP&A", "Start here"]),
    dict(id="driver-based-forecast", project="fpa", title="Driver-Based Forecast",
         subtitle="Build revenue from what causes it",
         html=card(body="Instead of 'last year plus 5%', revenue is built from operational drivers a manager can see and "
                        "influence.",
                   formula_label="Formulas",
                   formula="Customersₜ = Customersₜ₋₁ × (1 + growth − churn)   ·   Revenueₜ = Customersₜ × ARPU × Seasonₜ",
                   vars_=[("growth", "new customers per month, % of base"), ("churn", "customers lost per month, %"),
                          ("ARPU", "average revenue per user per month"), ("Season", "monthly weight, averaging exactly 1")],
                   example_label="Base case", steps=["1,000 customers, +3% growth, −2% churn",
                                                     "After 12 months: 1,000 × 1.01¹² = <span class='result'>1,127</span>"]),
         tags=["Forecasting", "Drivers"]),
    dict(id="arpu", project="fpa", title="ARPU",
         subtitle="Average revenue per user",
         html=card(formula_label="Formula", formula="ARPU = Revenue ÷ Customers (per month)",
                   insight="In this model a 10% move in ARPU changes profit ~5× more than a 10% move in growth — pricing is "
                           "usually the strongest lever in a subscription business."),
         tags=["SaaS", "Pricing"]),
    dict(id="scenarios", project="fpa", title="Scenarios (Worst / Base / Best)",
         subtitle="Consistent stories, not numbers nudged up and down",
         html=card(body="A scenario is a full set of driver values that could plausibly happen together: in a bad year growth "
                        "slows, churn rises and costs creep up at the same time.",
                   insight="Keep worst and best plausible, not extreme, and write down why you chose them."),
         tags=["Planning"]),
    dict(id="seasonality", project="fpa", title="Seasonality",
         subtitle="Moving revenue between months without changing the year",
         html=card(body="Twelve weights, e.g. 0.85 in January and 1.25 in December, multiply each month's revenue.",
                   insight="The weights must average exactly 1.0. While this project was built, a test caught weights "
                           "averaging 1.017 — quietly inflating annual revenue by 1.7%."),
         tags=["Forecasting"]),
    dict(id="tornado", project="fpa", title="Tornado (Sensitivity) Chart",
         subtitle="Which lever matters most?",
         html=card(body="Move one driver by ±10% while holding all others at base, record the change in annual profit, "
                        "repeat for every driver, and sort the bars from biggest to smallest. It looks like a tornado.",
                   insight="The top bar is what management should watch every week. A driver at the bottom can be set "
                           "once and left alone."),
         tags=["Sensitivity"]),
    dict(id="variance-analysis", project="fpa", title="Budget vs Actual (Variance)",
         subtitle="Favourable or unfavourable depends on the line",
         html=card(formula_label="Formula", formula="Variance = Actual − Budget     Variance % = Variance ÷ Budget",
                   insight="More revenue than budget is favourable; more cost than budget is unfavourable. The engine "
                           "shows only lines that miss by more than 5% in the wrong direction — 'management by exception'.",
                   example_label="Example from the app", steps=["Revenue −0.2% vs budget (looks fine)",
                                                                "COGS +9.3% vs budget (unfavourable)",
                                                                "Result: EBIT <span class='result'>−72%</span> — a flat top line hid a cost problem"]),
         tags=["Variance", "Reporting"]),
    dict(id="rolling-forecast", project="fpa", title="Rolling Forecast",
         subtitle="Actuals for closed months, forecast for the rest",
         html=card(body="As each month closes, its forecast is replaced with the real result, and the remaining months keep "
                        "the plan. The full-year view is always current instead of stale since January.",
                   insight="Pairs with a flexible budget: restate budgeted costs at the actual volume to split a variance "
                           "into 'we sold more' versus 'we were less efficient'."),
         tags=["Planning"]),
    dict(id="monte-carlo", project="fpa", title="Monte Carlo Simulation",
         subtitle="Thousands of possible years instead of three",
         html=card(body="Draw growth, churn and price at random around their base values, run the forecast, repeat 1,500 "
                        "times, and look at the spread of outcomes.",
                   insight="Report P10 / P50 / P90: 'there's a 10% chance profit is below X'. The answer depends on the "
                           "spreads you assume — state them."),
         tags=["Risk", "Simulation"]),
    # ------------------------------------------------------------ Bank valuation (Equity page, financial companies)
    dict(id="excess-return-model", project="equity", title="Excess-Return Model (banks)",
         subtitle="How banks and insurers are valued instead of a DCF",
         html=card(body="A bank's deposits and borrowings are its raw material, not financing, so free cash flow and EBITDA "
                        "say little. Instead start from book value (shareholders' equity) and add the value of every future "
                        "year's profit above what shareholders require.",
                   formula_label="Value", formula="Value = Book value + Σ (ROE − Ke) × Book value ÷ (1 + Ke)ᵗ",
                   vars_=(("ROE", "return on equity: net income ÷ book value"), ("Ke", "cost of equity from CAPM")),
                   insight="A bank earning exactly its cost of equity is worth exactly its book value (P/B = 1). "
                           "Above it, it trades above book; below it, below book.",
                   example_label="Worked example",
                   steps=("Book value $100, ROE 15%, Ke 10%: excess profit $5 in year 1.",
                          "If that lasted forever with no growth: $5 ÷ 10% = $50 extra, so value ≈ $150 (P/B 1.5).",
                          "Divit fades ROE in a straight line to the long-run ROE by year 5 (default: half of today's edge "
                          "lasts), because high returns attract competition.")),
         tags=["Valuation", "Banks"]),
    dict(id="price-to-book", project="equity", title="Price-to-Book (P/B)",
         subtitle="The main multiple for banks",
         html=card(body="Market value divided by book value (shareholders' equity). For banks, assets and liabilities are "
                        "mostly loans and deposits carried near their real value, so book value is a meaningful anchor.",
                   formula_label="Formula", formula="P/B = Market cap ÷ Book value = Price ÷ Book value per share",
                   insight="Justified P/B = (ROE − g) ÷ (Ke − g). A high P/B is only cheap or dear relative to the ROE behind it."),
         tags=["Multiples", "Banks"]),
    dict(id="return-on-equity", project="equity", title="Return on Equity (ROE)",
         subtitle="Profit per dollar of shareholders' money",
         html=card(formula_label="Formula", formula="ROE = Net income to common ÷ Common equity",
                   body="The single most important number for a bank's value: compare it with the cost of equity. "
                        "'Price implies ROE' on the Equity page is the lasting ROE today's price needs to be fair.",
                   insight="ROE can be pushed up by leverage. For banks, check the equity-to-assets ratio on the Statements page."),
         tags=["Ratios", "Banks"]),
    dict(id="book-value", project="equity", title="Book Value",
         subtitle="What shareholders own on paper",
         html=card(body="Total assets minus total liabilities, as reported on the balance sheet. Divit uses common equity "
                        "(preferred stock left out). For banks it grows as profits are kept rather than paid out.",
                   formula_label="Formula", formula="Book value = Assets − Liabilities (− preferred equity)"),
         tags=["Banks", "Balance sheet"]),
    dict(id="break-even", project="fpa", title="Break-Even Month",
         subtitle="When does the business start making money?",
         html=card(body="The first month operating profit (EBIT) turns positive. With fixed costs of $28K a month, you need "
                        "enough customers × price × margin to cover them.",
                   formula_label="Break-even customers", formula="Customers = Fixed costs ÷ (ARPU × (1 − COGS% − variable opex%))"),
         tags=["Planning"]),
]
