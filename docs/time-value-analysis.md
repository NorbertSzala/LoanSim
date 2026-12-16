# Phase 7 time-value analysis convention

Source: `source-requirements.md` §36 and the owner's 2026-12-13 decisions in
`harness/decision-log.md`. This is a separate analysis of validated, stored
monthly-model results. It does not change `core` repayment formulas, interest
accrual, cash settlement, or the stored scenario. It does not calculate RRSO,
forecast inflation or discount rates, rank loans, or recommend a product.

## Inputs and meanings

The user enters two independent constant **annual effective** assumptions:
an inflation rate `pi` and a discount rate `d`. Each is accepted in the
inclusive interval `[-0.99, 1.00]`, represented as a `Decimal` fraction
(`0.20` means 20%). A negative inflation rate models deflation. A negative
discount rate makes a future nominal payment worth more at the model origin.
Neither assumption is an observation, an automatically retrieved series, or
a forecast. The two outputs use the same validated credit cash flows but
different user-entered rates; they are not added together or used as a
default ranking. The GUI does not persist these assumptions in SQLite. An
optional report section records the entered rates with its bound snapshot.

## Cash-flow boundary and timing

Let `t = 0` be loan origination and `t = 1, 2, ...` the model's equal monthly
payment periods. Calendar dates label the stored schedule but do not enter
the discount exponent. All amounts are PLN. The financed balance at
origination is `initial_debt`. Define the net loan proceeds for this
financing-cost view as

`P = initial_debt - financed mandatory-credit charges - financed optional-credit charges`.

This includes the purchase loan and any financed acquisition charges; the
latter are acquisition spending funded by the loan, not financing charges.
The period-zero outflow `C[0]` is the own-funds mandatory and optional credit
charges due at origination. For each stored payment row `t >= 1`, `C[t]` is
its actual cash outflow less own-funds acquisition-charge events due in that
period. Thus mandatory installments, applied extra principal, interest,
and own-funds credit charges remain in the cash flow. Financed credit charges
are included once, through their later debt repayment rather than as an
extra period-zero payment. Down payment, property price, and acquisition
charges paid from own funds are excluded. The stored result must reconcile
with its rows and charge events before analysis.

For either annual effective rate `r` (`pi` or `d`), define

`K(r) = C[0] - P + sum(C[t] / (1 + r) ** (t / 12) for t = 1..payoff_month)`.

The inflation output `K(pi)` is the net borrowing cost expressed in
period-zero purchasing-power PLN under the *assumed constant inflation*.
The present-value output `K(d)` is the net present value of the same
borrowing cash flows under the *assumed discount rate*. These are signed
net values: a negative result can arise from the modeled time value of
delayed repayment and does not mean that a lender pays the borrower.
At `r = 0`, `K(0)` must equal the stored nominal financing cost exactly;
otherwise analysis refuses the snapshot. This identity also guards against
double-counted financed charges and acquisition spending.

## Precision, provenance, and presentation

Use a fixed 50-significant-digit `Decimal` context and `ROUND_HALF_UP`,
independent of the caller's context. Preserve full intermediate precision
when discounting each cent-settled stored cash flow. Round only displayed
monthly and total analysis amounts to PLN 0.01 with `ROUND_HALF_UP`; the
sum of individually displayed rows may differ by a cent from a displayed
total calculated from unrounded discounted values. For magnitudes of at least
PLN 10^15, display approximately twelve significant digits in scientific
notation with an `≈` marker to keep GUI and PDF/XLSX tables readable; the
GUI row tooltip retains the full internal value. This presentation shortcut
does not change the calculation. Do not recalculate the
underlying loan. Expose both rates, the cash-flow scope, model-period
timing, the zero-rate nominal reconciliation, engine/convention identity,
and any historical or hypothetical rate-path provenance. A result becomes
stale when its bound stored snapshot or analysis inputs change; an export
must discard a stale optional section rather than attach it to another
scenario. A variable future loan-rate path remains an assumption even
when the time-value input is fixed.

## Independent numerical references

The discounting relation for a cash flow at an annual effective rate is
the present-value formula in [OpenStax, *Timing of Cash Flows*](https://openstax.org/books/principles-finance/pages/9-1-timing-of-cash-flows).
The interpretation of negative inflation as deflation follows
[OpenStax, *Applications of TVM in Finance*](https://openstax.org/books/principles-finance-2e/pages/7-4-applications-of-tvm-in-finance).
The following LoanSim references are derived independently from the
documented cash flows, not by calling the analysis implementation:

1. A two-month PLN 1,000 loan at 12% nominal annual interest has two
   cent-settled payments of PLN 507.51 under the existing verified core
   reference. With no charges, `K(0) = 2 * 507.51 - 1000 = 15.02` PLN.
   At a 20% annual effective discount rate, let `q = 1.2 ** (1/12)`.
   The closed form `507.51 * (q + 1) / q**2 - 1000` is
   `-7.822268551448208971...` PLN, displayed as **-7.82 PLN**.
2. A zero-interest, twelve-month PLN 1,200 loan with a PLN 60 financed
   mandatory credit charge has twelve PLN 105 installments. Add a PLN 120
   own-funds optional credit charge in month 12 and a PLN 50 own-funds
   acquisition charge at origination. The acquisition charge is excluded;
   `K(0) = 12 * 105 + 120 - 1200 = 180.00` PLN. At a 20% annual effective
   rate, `q = 1.2 ** (1/12)` and the geometric-series closed form
   `105 * (1 - 1/1.2) / (q - 1) + 120/1.2 - 1200` is
   `43.083296075278455544...` PLN, displayed as **43.08 PLN**.

The references exercise a signed result, financed-charge timing,
own-funds charges, and the exclusion of acquisition spending. Focused
regressions must also cover the inclusive rate endpoints, rates outside
the approved range, zero rates, caller Decimal-context changes, corrupted
cash-flow totals, stale GUI responses, and PDF/XLSX snapshot bindings.
