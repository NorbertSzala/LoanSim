# Owner decision log

Record approvals only after they are explicitly received. A proposal is not an approved decision.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-10-24 | Current work is limited to documentation and work-rule configuration. | The broader Phase 0 would include scripts, tests, Python/CI setup, and a GUI shell; those remain unauthorized. | Explicit response in this task. | Entire repository and phase gating. |
| 2026-10-24 | Translate and update the existing root `AGENTS.md` and fill the five empty domain documents, preserving the original restrictions. | Leaving them unchanged would prevent the requested English instruction and documentation handoff. | Explicit response in this task. | `AGENTS.md`; five existing `docs/` files. |
| 2026-10-24 | Authorize the remaining Phase 0 foundation under source §29, with Phase 1 and history-changing Git operations excluded. | The prior documentation-only boundary left installation, startup, tests, and CI unimplemented. This authorization permits those foundation deliverables but no financial or product features. | Explicit owner message in this task. | Phase 0 software, configuration, tests, CI, and harness. |
| 2026-10-24 | Track only the two new LoanSim project skills; keep five imported third-party skills local and ignored. | Tracking all imported skills would require a broader audit and ongoing maintenance; the small allowlist gives a reproducible project configuration. | Explicit owner response in this task. | `.gitignore`, `.agents/skills/`, migration documentation. |
| 2026-10-24 | Set the Phase 0 minimum Python version to 3.11. | Python 3.12+ would narrow supported environments; 3.11+ retains broader compatibility while requiring a newer interpreter than the local system 3.9.6. | Explicit owner response in this task. | `pyproject.toml`, lockfile, CI, installation checks. |

No financial or mathematical modeling convention has been approved by these decisions.

## Later owner authorization on 2026-10-24

The following explicit owner message supersedes the older documentation-only and two-skill limits above. The older rows remain as history, not current restrictions.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-10-24 | Complete remaining Phase 0, create and make Git-visible all three project skills, and select a small useful set of Codex hooks. | Leaving the earlier two-skill/no-hook state would omit the final source appendix and owner-requested configuration. Hooks still require verified trust and execution before an operational claim. | Explicit current owner message. | Phase 0, `.agents/skills/`, `.codex/`, documentation and tests. |
| 2026-10-24 | Authorize `git add` only for exact inspected and verified Phase 0 files; leave them staged and uncommitted. A later explicit commit order permits that commit after staged-diff review and fresh checks. Push requires a separate explicit order. | Without staging, the handoff omits the owner-requested index state; automatic commit or push would remove the owner's control. | Explicit current owner message. | Git workflow, `AGENTS.md`, work rules. |
| 2026-10-25 | Trust the reviewed project `SessionStart` hook definition in Codex and try an actual run. | Leaving the hook installed but inactive would prevent an operational claim; trust applies to the exact reviewed definition and does not grant Git or phase authority. | Explicit owner reply: “Tak, zatwierdź ten hook”. | `.codex/hooks.json`, `.codex/hooks/session_start.py`, local Codex trust state. |
| 2026-10-25 | Treat `VERIFY_PROGRESS_PROMPT.md` as an owner-provided LoanSim audit checklist and make it discoverable to agents as project material. | Leaving it as an unexplained local file makes an intended audit procedure appear extraneous; identifying it in project instructions and handoffs preserves its review-only purpose. This decision does not itself authorize Git staging, a commit, or a push. | Explicit owner instruction in the current task. | `VERIFY_PROGRESS_PROMPT.md`, root instructions, prompts, workflow, and Phase 0 handoff. |
| 2026-10-25 | Keep `VERIFY_PROGRESS_PROMPT.md` local and Git-ignored; stage the other current changes and request their publication and merge on GitHub. | Ignoring the checklist preserves the owner's local copy but means fresh checkouts and source distributions cannot use it. The only remote branch observed is `master`, so there is no existing source branch to merge. A commit still needs a separate explicit order under `AGENTS.md`. | Explicit owner instruction in the current task. | `.gitignore`, audit-checklist references, Phase 0 handoff, and Git workflow. |
| 2026-10-25 | Make the necessary shared project files available to future agents starting from a fresh checkout. | Ignoring all Markdown would omit repository instructions, source requirements, decisions, plans, and the status file required by the shared hook. Keep the specifically designated local audit checklist and imported skills ignored; stage the reviewed Phase 0 project files under the prior staging authorization. This decision does not authorize a commit or push. | Explicit owner request to make future agent startup easy. | `.gitignore`, `README.md`, Phase 0 handoff, and Git index. |

The Phase 0 messages above did not approve a future phase or financial convention. The later modeling decisions below are separate and do not authorize implementation.

## Phase 1 modeling decisions on 2026-10-25

The owner answered the modeling-choice request with explicit defaults for an approximate general simulator. These decisions refine the source and Phase 1 plan; they do not authorize starting Phase 1, staging, committing, or pushing. `docs/financial-assumptions.md` preserves the exact approved boundary and remaining open questions.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-10-25 | Build an approximate, general mortgage simulator for repeatable scenario comparison rather than reproducing a named bank contract to the cent. Disclose that results are estimates. | Contract-exact modeling would require product-specific dates, terms, and fee rules and could yield different payment rows. | Explicit owner message beginning “Celem ogólnym jest zbudowanie ogólnego modelu”. | Phase 1 modeling purpose and result labels. |
| 2026-10-25 | Use twelve equal monthly periods, annual nominal rate divided by 12, one initial full disbursement, and start dates only for schedule presentation. Defer actual-day and irregular-period accrual; allow a future Actual/365 extension. | Calendar-day accrual would change interest for unequal months and payment-date shifts. | Explicit owner section “1. Odsetki i daty”. | Interest and schedule conventions. |
| 2026-10-25 | Default to PLN; use `Decimal`, higher-precision intermediate work, two-decimal `ROUND_HALF_UP` settlement, one interest rounding at each period end, and a final payment adjusted to zero balance. | Other rounding modes or points change payment and total amounts. Remaining row-level points still need a decision. | Explicit owner section “2. Zaokrąglenia”. | Monetary arithmetic and reconciliation. |
| 2026-10-25 | Model variable nominal interest as reference index plus margin, with monthly changes at period start; accept a supplied POLSTR 1M compounded-index value without daily re-compounding. Carry the last known rate forward only as a labeled constant-future-rate scenario; do not fabricate historical observations or use information unavailable on the applicable date. Periodically fixed rates retain protection length and an explicit follow-on rule or hypothetical scenario. | An unstated forecast or look-ahead historical value would misrepresent the rate path and results. Interior-gap and input-provenance details remain open. | Explicit owner section “3. Zmienne oprocentowanie”. | Rate paths and provenance. |
| 2026-10-25 | Support annuity and declining installments, one-time and regular extra principal, fixed extra amounts, combined monthly-payment caps, and term-shortening or installment-reduction responses. Allocate due charges, interest, scheduled principal, then extra principal; apply overpayment after the mandatory installment. Default charges to zero and defer overpayment commissions and bank-specific settlement mechanisms. Detect interest shortfalls, prevent overpaying the remaining obligation, and preserve identical-cash-flow equivalence. | Recalculation and insufficient-payment rules affect mandatory installments and payoff duration; those details remain open. | Explicit owner section “4. Raty i nadpłaty”. | Amortization and overpayment strategies. |
| 2026-10-25 | Separate principal, interest, mandatory credit charges, optional charges, and acquisition expenses. Charges carry one-time/recurring and financed/own-funds metadata; report distinct interest, financing cost, loan repayments, and property-purchase-related spending without double-counting financed charges. | Alternative fee-capitalization and total definitions change principal and reported costs; exact equations remain open. | Explicit owner section “5. Koszty”. | Cost model and named totals. |
| 2026-10-25 | Phase 1 includes annual nominal interest, simplified effective annual interest under monthly compounding, nominal interest, modeled financing charges, total repayments, and modeled payoff time. Never label the simplified rate official RRSO. Defer fuller RRSO from complete dated discounted cash flows to a later separately authorized scope. Require unit, boundary, regression, and independent formula checks. | Full RRSO requires additional cash-flow classification and timing rules; a simple rate conversion cannot substitute for it. | Explicit owner sections “6. APR / RRSO” and “7. Ogólne zasady”. | Phase 1 metrics, later RRSO, verification. |

The owner did not issue the separate “Start Phase 1” authorization requested in the preceding exchange. Phase 1 remains locked. Material unresolved choices are listed in `docs/financial-assumptions.md`; silence is not approval.

## Phase 1 implementation authorization and detailed choices on 2026-10-25

The owner explicitly replied, “zgadzam się na Twoje rekomendacje. Rozpocznij fazę 01”. This authorizes Phase 1 implementation under the approximate model, including the seven recommendations presented immediately before that reply. It does not authorize Git staging, a commit, a push, or Phase 2. The preceding paragraph records the historical state before this reply.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-10-25 | Start Phase 1 under the approved approximate monthly profile; retain Phases 2–7 as locked. | Without this separate instruction, modeling decisions alone did not permit implementation. | Explicit “Rozpocznij fazę 01”. | Phase authorization. |
| 2026-10-25 | For term shortening, preserve the planned principal repayment pace after extra principal; for installment reduction, recalculate over the remaining target period. Recalculate a mandatory installment at a rate reset using the remaining payoff target. | Recalculating after every overpayment would lower obligations and can remove the intended shortening; leaving a rate-reset installment unchanged can create a different payoff date or interest shortfall. | Explicit acceptance of recommendation 1. | Amortization and rate resets. |
| 2026-10-25 | Put the first displayed installment one month after the start and preserve month-end anchoring for dates. | A simple clamp can drift from the 31st to the 28th in later months, changing displayed dates and observation matching. | Explicit acceptance of recommendation 2. | Schedule dates. |
| 2026-10-25 | Settle each payment and balance to cents every period and clear any residual in the final payment. | Extended-precision balances can produce different later rounded interest and a different last payment. | Explicit acceptance of recommendation 3. | Row-level rounding. |
| 2026-10-25 | Require an initial rate, reject missing historical/interior observations, and carry the last known value only into labeled future constant-rate periods. Expose each period's rate and label any summary rate as the initial rate. | Filling historical gaps would present unobserved values as data; a single unlabeled rate would hide path changes. | Explicit acceptance of recommendation 4. | Rate-path completeness and metrics. |
| 2026-10-25 | Reject payment capacity below due charges and interest; cap an excess requested extra repayment at the actual payoff amount and disclose applied versus requested values. | Negative amortization or an overpayment beyond the balance needs a separate product rule. | Explicit acceptance of recommendation 5. | Payment validation and final settlement. |
| 2026-10-25 | Add a financed charge once to initial debt and separately report acquisition-date outlay and lifetime buyer cash outflow. | Treating a financed charge as own-funds paid, or counting it twice, changes debt, interest, LTV, and totals. The financed-recurring-charge combination remains separately open. | Explicit acceptance of recommendation 6. | Costs and totals. |
| 2026-10-25 | Limit Phase 1 to the approved one-time/regular fixed-amount or payment-cap overpayments, PLN, and nonnegative total nominal rates; defer other source-level variants. | Adding percentage/custom/liquidity schedules, promotional margins, other currencies, and negative-rate policy now expands formulas and tests. | Explicit acceptance of recommendation 7. | Phase 1 input breadth. |

The treatment of a recurring charge marked as financed was pending at this point. The subsequent owner decision below resolves it.

## Phase 1 recurring-charge funding decision on 2026-10-25

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-10-25 | Variant A: finance only one-time charges due at loan origination. Recurring charges remain modeled but must be paid from own funds, appear separately and in actual monthly cash outflow and applicable cost totals, and never increase principal. Reject a recurring charge marked as financed with a clear validation error. Do not capitalize all future charges at origination; financing a recurring charge when due may be considered later. | Capitalizing all future recurring charges upfront would increase initial debt and interest and could charge for periods after early payoff. Silently changing the selected funding mode would hide a material input error. | Explicit owner message beginning “Wybieram wariant A”. | Charge validation, amortization, monthly budget burden, cost totals, documentation, and tests. |

## Final CI gate and revised hook approval on 2026-11-01

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-01 | Require a green hosted GitHub Actions run for the exact delivered commit on Ubuntu, macOS, and Windows before final phase closure, including Phases 0 and 1. Every required job and step must pass. | Local checks or a configured workflow alone do not establish cross-platform success. The published Phase 0 and Phase 1 commits currently have failing hosted runs, so their local completion is distinct from final closure. | Explicit owner instruction: “dodaj wymaganie zielonego przebiegu CI dla trzech systemow”. | Phase acceptance, testing strategy, CI handoff, status, and roadmap. |
| 2026-11-01 | Approve the current local revision of `.codex/hooks/session_start.py` that reads the Phase 1 status row and keeps later phases locked; reviewed script SHA-256 `7546a316ff33977b78fde6765954f0f685d64ce123c69c67e6556d4fc18340d7`. | The 2026-10-25 trust decision covered the preceding exact definition. Approval of this revision does not prove a hosted or Windows hook execution and does not authorize a later script change or any Git action. | Explicit owner response: “akceptuje”. | SessionStart hook definition and its trust boundary. |

## Phase 2 authorization and interface decisions on 2026-11-01

The owner instructed the agent to produce the code for Phase 02, then explicitly selected options `1A, 2A, 3A`. These choices authorize the single-scenario desktop and history scope described below. They do not authorize staging, commit, push, a later phase, or a modification to the separately trusted `SessionStart` hook.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-01 | Start Phase 2 only; keep Phases 3–7 locked. | The existing roadmap marked Phase 2 locked until a separate owner instruction. | “wyprodukuj kod potrzebny do zrealizowania 02 phase”. | Desktop interface, local persistence, verification, and phase documentation. |
| 2026-11-01 | Use a Polish single-scenario form with lockable inputs, visible entered/derived origin, explanations, and errors associated with inputs. Keep localization strings in a separate presentation catalog. | A simpler read-only derivation form would omit requested locks and the full FIN-007 interaction. | Explicit selection `1A`. | GUI workflow and validation. |
| 2026-11-01 | Use versioned local SQLite storage with original inputs, derived provenance, complete result snapshots, atomic migration and writes, explicit deletion confirmation, and no automatic history cleanup. | Saving inputs only and recalculating on reopen could change a historical result after an engine update. | Explicit selection `2A`. | Scenario storage, reopening, duplication, recovery, and integrity. |
| 2026-11-01 | Use a Qt-only single-scenario principal-balance chart with a numeric table; run calculations and storage outside the UI thread. | An additional chart library would increase dependency and cross-platform verification burden. | Explicit selection `3A`. | Chart and responsiveness. |

## Phase 3 authorization on 2026-11-08

The owner's explicit request to proceed to Phase 3 authorizes implementation of the Phase 3 comparison and visualization scope. The six following choices were separately requested and approved later in the same turn; authorization alone did not settle them. Neither authorization nor those choices permit staging, commit, push, Phase 4, or a modification to the trusted SessionStart hook.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-08 | Start Phase 3 comparison and visualization only; keep Phases 4–7 locked. | The prior roadmap kept Phase 3 locked until a separate owner instruction. | “przejdz prosze do fazy 3. Zaimplementuj ją” | Analysis, GUI comparison, local comparison persistence, verification, and Phase 3 documentation. |
| 2026-11-08 | Show selected scenarios together with warnings about differing assumptions; show a direct financing-cost difference only when baseline conditions are comparable. | Blocking the entire view would prevent inspection of useful paths; showing every cost difference could imply comparability despite different loan amount, start date, fees, or engine convention. | Explicit selection of “Pokazuj razem z ostrzeżeniem; różnice kosztów tylko dla zgodnych”. | Comparison policy, dashboard, and tests. |
| 2026-11-08 | Use fixed annual nominal rate versus fixed monthly extra principal for the first sensitivity grid; report total interest, financing cost, and effective payoff duration. | A term/down-payment grid would answer a different question; all source examples at once would expand the modeling and interface surface. | Explicit selection of “Stała stopa nominalna × miesięczna nadpłata; odsetki, koszt i czas spłaty”. | Sensitivity calculation and heatmap. |
| 2026-11-08 | Store named comparison sets and each scenario's group in versioned local SQLite. | Session-only sets would disappear; embedding sets in scenario snapshots would entangle saved financial results with comparison metadata. | Explicit selection of “W SQLite jako nazwane zestawy i przypisanie scenariusza do grupy”. | Data migration, history, and comparison controls. |
| 2026-11-08 | Show unavailable values as N/D with a reason; distinguish chart series by color and line pattern and provide a numeric table. | Blank or omitted cells hide infeasible inputs, while color alone is insufficient for some readers. | Explicit selection of “Brak jako N/D z powodem; kolor plus wzór linii i tabela”. | Chart accessibility and sensitivity cells. |
| 2026-11-08 | Build the financing-cost waterfall from interest and credit charges; show principal and acquisition costs separately. | Including financed charges both in principal and in an undifferentiated total could double count them; cash-outflow-only categories would answer a different question. | Explicit selection of “Odsetki i opłaty tworzą koszt finansowania; kapitał i koszty nabycia pokazuj osobno”. | Waterfall and cost reconciliation. |
| 2026-11-08 | Default the comparison plot to outstanding principal by loan month; retain actual dates in the numeric table. | A calendar-date axis or initial financing-cost view would emphasize a different comparison. Both axes and other metrics remain available interactively. | Explicit selection of “Miesiąc kredytu; na start saldo, z datą w tabeli”. | Dashboard defaults and chart tests. |
| 2026-11-11 | Fully restore a named comparison's ordered members, selected metric, horizontal axis, series visibility, and displayed set name. Existing sets without view fields reopen with balance by loan month and all members visible. | Retaining IDs alone loses the saved analysis view; persisting display state adds a versioned SQLite migration and restoration checks. | Explicit reply “zaimplementuj pelne odtwarzanie” to the audit's recommendation to include metric, axis, and visibility. | Named sets, SQLite schema 5, comparison dashboard, and tests. |
| 2026-11-11 | Require an explicit save kind for scenario updates: metadata-only edits preserve the historical engine version and reject changed financial inputs or results; recalculations stamp the current engine version even when the numerical result is identical. | Inferring intent from equality can falsely retain an old version after a real recalculation; always stamping the current version mislabels metadata-only edits. | Explicit owner selection of “Jawny typ zapisu (zalecane)” during the Phase 3 audit-plan remediation. | Scenario repository update contract, GUI save workflow, and provenance tests. |

## Phase 4 authorization on 2026-11-15

The owner instructed the agent to implement the next phase after Phase 3. This authorizes Phase 4 risk and optimization work under source §33, but does not itself settle financial risk criteria, ranking defaults, stress paths, break-even path families, search bounds, missing-data treatment, or advice wording. The subsequently approved material choices are recorded below. No staging, commit, push, provider, export, full RRSO, or Phase 5–7 work is authorized by this instruction.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-15 | Start Phase 4 risk and optimization only; keep Phases 5–7 locked. | The prior roadmap kept Phase 4 locked until a separate owner instruction. | “przejdz do implementacji nastepnej fazy” after Phase 3 delivery. | Phase 4 analysis, GUI, tests, and documentation within separately approved material choices. |

## Phase 4 product choices on 2026-11-15

The owner selected the following answers to grouped alternatives and their follow-ups. Earlier rows preserve the choice context at the time; later rows settle the noted open details. These choices do not authorize Git staging, commit, push, or later phases.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-15 | Default cost order uses modeled financing cost only among scenarios with comparable baseline conditions. Unknown future rates make any order conditional on the disclosed assumed path. Show maximum mandatory payment, income ratio, budget breach, and reserve as separate safety indicators without a combined score. | Requiring a fresh objective choice for every comparison avoids a default but slows common use; a composite safety score would hide conflicting indicators. | Selected option A, “domyślny koszt, osobne ryzyka”. | Rankings, risk views, wording, tests. |
| 2026-11-15 | Support user-defined multidimensional hypothetical rate paths and a graphical editor, rather than only predefined parallel shocks or a one-parameter table. | The chosen editor is more flexible but requires a precise interpolation rule, an auditable monthly table, and a break-even display that does not presume a unique root; those follow-up choices remain open. | Selected option B, “dowolne ścieżki użytkownika”, then “Graficzny edytor wielu parametrów”. | Stress paths, break-even analysis, GUI. |
| 2026-11-15 | Search may vary down payment and rate-plan type in addition to term, installment type, and monthly overpayment. Use explicitly entered finite lists of down payments, terms, extras, and approved rate plans; display combination count and reject more than 1000 without sampling. | Automatic grid spacing hides search resolution; a smaller variable set would miss down-payment and rate-type trade-offs. | Selected option B, “również wkład i typ stopy”, then option A, “jawne listy, limit 1000”. | Optimization enumeration and controls. |
| 2026-11-15 | With a fixed property price, present financing cost, initial cash, and required-payment burden as separate Pareto objectives across varying down payments; make a cheapest-loan cost ranking only within groups with the same down payment and loan amount. | One buyer-outflow ranking across different down payments would need a time horizon and discounting convention and could favor an unmodeled opportunity cost. | Selected option A, “Pareto i ranking w grupach”. | Comparability, Pareto display, objective tests. |
| 2026-11-15 | Accept monthly net income, fixed non-loan expenses, available liquid reserves, and a total monthly loan-outflow limit. Per month, calculate mandatory loan payment with charges divided by income, actual loan outflow over the limit, and reserve coverage as reserves divided by fixed expenses plus mandatory loan payment with charges; show the worst month and N/D for missing inputs. | Reporting only maximum mandatory payment avoids personal-budget assumptions but omits requested affordability and reserve measures. | Selected option A, “jawny budżet i rezerwa”. | Risk inputs, metrics, GUI, stress tests. |
| 2026-11-15 | In the mandatory burden and income-ratio indicator, add only mandatory credit charges due in that month; optional charges and voluntary overpayments remain in actual outflow and budget-breach metrics. | Adding all payable charges to the contractual burden would classify optional expenses as mandatory. | Selected option A, “tylko obowiązkowe opłaty”. | Risk metric classification, labels, tests. |
| 2026-11-15 | The graphical hypothetical nominal-rate editor uses control points at model months and holds each value until the next point; a monthly table exposes and permits exact corrections. Do not interpolate intermediate values. | Linear interpolation would generate new rates in months the user did not directly specify. | Selected option A, “skokowo, z tabelą”. | Stress path builder, Qt editor, provenance. |
| 2026-11-15 | Multidimensional break-even analysis shows a two-parameter cost-difference grid with advantage regions and near-equality cells, plus all crossings or an absence report on a selected one-dimensional slice. | A grid without slices gives less precise threshold information; assuming a unique crossing would be misleading. Exact near-equality tolerance remains open. | Selected option A, “siatka i przekroje”. | Break-even engine, heatmap, numeric table. |
| 2026-11-15 | Equal break-even cost means exact equality of modeled cent-settled costs. A near-equality label requires a PLN tolerance explicitly entered by the user; the slice reports every sampled sign-change interval, not a numerically invented root. | A hidden ±1 PLN tolerance and a single numerical root would suggest unwarranted precision. | Selected option A, “jawny próg i przedziały”. | Break-even classification, GUI inputs, tests. |
| 2026-11-15 | Additional stress scope uses monthly stepwise income paths for risk indicators, complete removal of regular voluntary extras in an alternative simulation, explicit fixed increases to selected recurring charges, and an explicit reduction of starting liquid reserves. Keep the existing `core` formula set. | Temporary month-specific overpayment or charge suspension would require a new repayment schedule rule and a financially material core change. | Selected option A, “zakres obecnego silnika”. | Stress request, risk series, GUI, numerical tests. |
| 2026-11-15 | If any modeled month has zero net income, the aggregate maximum mandatory-payment-to-income ratio is N/D and no comparison leader is named for that indicator. Keep the monthly values and the reason visible. | Taking the maximum of only defined months would conceal the zero-income month; treating the ratio as infinite would introduce a new numeric convention. | “N/D dla całej serii i bez lidera (zalecane)”. | Risk aggregation, saved-scenario comparison, GUI, regression tests. |
| 2026-11-15 | Suspending regular voluntary extras in a stress run also disables the total-monthly-payment cap that generates extra principal. Preserve explicit one-time extras. | Leaving the cap active would create regular extras in a run labeled as having them suspended. | “Tak, wyłącz też limit generujący nadpłatę (zalecane)”. | Stress simulation, numerical tests, disclosures. |

## Phase 4 stress-delta decision on 2026-11-19

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-19 | Present the change in maximum mandatory burden including only due mandatory credit charges. Subtract the baseline maximum monthly burden from the stressed maximum monthly burden. | A delta of scheduled mandatory installments alone would be zero when only a mandatory charge rises from 10 to 20 PLN, while the approved burden rises from 1010 to 1020 PLN. | Explicit selection of “Obciążenia z obowiązkowymi opłatami: +10 PLN (zalecane)” during the Phase 4 audit repairs. | Stress result API, GUI label, reference tests, financial assumptions. |
| 2026-11-19 | Keep the stress maximum-burden delta based on full re-simulation. An optional charge is not directly included in mandatory burden, but may indirectly change later mandatory installments by reducing a cap-generated overpayment before a rate reset. Disclose and test that effect. | Forcing a zero delta for every optional-charge-only change would no longer report the stressed maximum minus the baseline maximum under the approved full core rerun. A separately named direct-charge effect could be added only with a new definition. | Explicit selection of “Tak — pełna ponowna symulacja (Recommended)” in response to the Phase 4 audit finding. | Stress interpretation, GUI disclosure, reference tests. |

## Phase 4 delivery instruction on 2026-11-21

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-21 | Apply all necessary Phase 4 corrections and create a commit after verification. Pushing and phase closure remain separate. | Leaving the changes uncommitted would prevent identifying an exact delivery SHA for the required hosted CI gate. A local commit alone does not run that gate. | “nanies wszelkie niezbedne poprawki a potem zrob commit”. | Phase 4 local worktree and Git delivery. |

## Phase 5 authorization on 2026-11-21

The owner instructed the agent to proceed to Phase 5 after the Phase 4 delivery commit passed exact-commit hosted Ubuntu, macOS, and Windows CI. This authorizes reporting and exports under source §§17–18 and 34. It does not itself settle report detail, layout, charts, file replacement, disclosures, or PDF library/font licensing. The owner has been asked for those decisions. No staging, commit, push, provider, full RRSO, or Phase 6–7 work is authorized by this instruction.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-21 | Start Phase 5 reporting and exports only; keep Phases 6–7 locked. | The prior roadmap kept Phase 5 locked until a separate owner instruction. | “przejdz do fazy 5”. | Reporting, export GUI, tests, and Phase 5 documentation within separately approved material choices. |

## Phase 5 report choices on 2026-11-22

The owner answered the grouped Phase 5 alternatives. These approvals do not authorize Git staging, commit, push, providers, full RRSO, or Phases 6–7.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-22 | Put summary and assumptions first, then the complete monthly schedule in both PDF and XLSX; include a comparison table for multiple selected scenarios. | A shortened PDF would be easier to scan but would require XLSX for monthly detail. | “Pełny harmonogram w PDF i XLSX (zalecane)”. | Report schema, PDF and XLSX layout, reconciliation tests. |
| 2026-11-22 | Include principal-balance and cost-breakdown charts in both PDF and XLSX. | Charts only in one format or no charts would reduce size and implementation work but omit the same visual analysis from the other format. | “Wykresy w PDF i XLSX (zalecane)”. | Report charts, accessibility tables, visual tests. |
| 2026-11-22 | Use an atomic write and replace an existing destination only after explicit confirmation in the GUI. | Automatic renaming avoids a confirmation but creates additional copies; silent replacement risks loss of a user file. | “Potwierdzenie zastąpienia (zalecane)”. | Export file writer and GUI flow. |
| 2026-11-22 | Use ReportLab for PDF and bundle a Noto Sans font with its SIL OFL 1.1 license text. | Qt PDF with a system font would avoid the extra dependency and bundled font but vary across operating systems and may lack Polish glyphs. | “ReportLab + Noto Sans (zalecane)”. | PDF generator, package data, dependency and license review. |
| 2026-11-22 | Print this exact disclosure in both formats: “Wyniki są szacunkową symulacją według opisanych założeń, nie ofertą kredytową. Mogą różnić się od harmonogramu banku. Uproszczony wskaźnik roczny nie jest ustawowym RRSO.” | Owner-supplied alternative wording could change the warning's meaning or require a separate legal review. | “Zatwierdzam podany tekst (zalecane)”. | Report disclosures and content tests. |
| 2026-11-22 | Export a current valid calculation even before saving it to history, labeling that result as unsaved; also export selected saved comparisons. | Requiring a saved scenario would simplify provenance but add a save step before every single-case export. | “Aktualny wynik i zapisane porównania (zalecane)”. | Report case identity and GUI export entry points. |
| 2026-11-22 | Include completed Phase 4 analysis outputs as optional report sections only while their inputs still match the exported scenario or comparison; disclose their assumptions. | Omitting these sections would simplify the report but fail to document the analyses the user just performed. Including stale results would misrepresent the scenario. | “Aktualne analizy jako sekcje opcjonalne (zalecane)”. | Report attachments, worker binding, GUI and content tests. |

## Phase 5 XLSX precision decision on 2026-11-27

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-27 | Store values exceeding 15 significant digits as exact, visibly marked text in XLSX; keep values within that limit numeric. Label separate numeric chart helpers for over-limit values as visual approximations. | Refusing the export would preserve numeric purity but deny a valid report; silently rounding numeric cells would change validated amounts. Text cells preserve the displayed decimal value but cannot be used directly as spreadsheet numbers. | “wybieram tą opcje”, referring to the recommended exact-text option in the immediately preceding exchange. | XLSX summaries, schedules, assumptions, analyses, chart source data, documentation, and regression tests. |

## Phase 5 delivery and status instructions on 2026-11-29

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Commit and push the reviewed Phase 5 worktree after fresh local checks and staged-diff review. | Keeping it local would leave no exact delivery SHA for the required hosted gate. | “zacommituj i wypchnij zminay”. | Phase 5 delivery commit `36619ae301e3aabc2017fa19549bc49fc72543da` on `origin/master`. |
| 2026-11-29 | Correct the repository's Phase 5 status in a follow-up documentation commit after the exact-delivery hosted gate passed. | Rewriting the published delivery commit would change its SHA and require history rewriting; a follow-up commit preserves the verified delivery SHA. No new push instruction was given for this documentation commit. | “popraw status w commcie”. | Phase 5 status, plan, traceability, context, and log documents. |

## Phase 6 authorization on 2026-11-29

The owner's request to proceed to the next phase after Phase 5 closure authorizes Phase 6 work under source §§19–20 and 35. It does not settle provider rights and access, observation-to-period mapping, historical proxies, gap handling, backtesting interpretation, or cache retention. Those choices are pending separate responses and are not approved by silence. No staging, commit, push, full RRSO, or Phase 7 work is authorized by this instruction.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Start Phase 6 historical data and providers only; keep Phase 7 locked. | Phase 6 was locked in the prior roadmap; its data and financial conventions still need explicit decisions. | “przejdz do nastepnej fazy projektu” after Phase 5 closure. | Phase 6 source research, CSV import, provider abstraction, offline data handling, backtesting, tests, and documentation within approved material choices. |

## Phase 6 data and backtesting choices on 2026-11-29

The owner selected the following answers to grouped Phase 6 alternatives. The local CSV, maximum observation age, and retention details were settled in the next section; exact external provider access terms remain open. These approvals do not authorize Git staging, commit, push, or Phase 7.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Build local CSV and rate-series handling first. Do not automatically retrieve GPW Benchmark or NBP data until source rights and access methods are separately verified. | Immediate public-page retrieval could cross data-use restrictions; waiting for a licensed feed before any code would delay local import. | “CSV i lokalne dane teraz; automatyczne źródła dopiero po potwierdzeniu dostępu i praw (zalecane)”. | Provider boundary, CSV import, source policy. |
| 2026-11-29 | For the simplified monthly model, select the latest value published before each model period starts and label this as a monthly reset, not a reconstruction of a particular contract's 3M/6M reset. | Requiring explicit month assignments avoids mapping but burdens users; contract-specific resets need separate rules and inputs. | “Ostatnia opublikowana wartość przed początkiem każdego miesiąca modelu, jawnie opisana jako miesięczny reset (zalecane)”. | Historical rate-path mapping, backtest disclosures, tests. |
| 2026-11-29 | Reject gaps, apply no automatic proxies, preserve the exact data version, and label backtesting as a simulation under user-supplied assumptions. | Gap filling or implicit proxies could change payments without an observed value; presenting the result as an actual historical loan would overstate what rates alone establish. | “Odrzuć luki; bez automatycznych proxy; zachowaj wersję danych; backtest jako symulację przy założeniach użytkownika (zalecane)”. | Missing-data policy, provenance, versioned storage, analysis and GUI wording. |

## Phase 6 local-data details on 2026-11-29

These choices settle the local CSV, freshness, and storage rules. A future automatic source still needs verified access rights and a separate owner decision. No Git staging, commit, push, or Phase 7 work is authorized.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Support one documented UTF-8 CSV template with headers, ISO dates, and annual rates expressed in percent; do not infer columns, encoding, or units. | Configurable mapping would accommodate more files but make unit/date mistakes harder to detect; source-specific-only import would delay local use. | “Jeden opisany szablon UTF-8 z nagłówkami, datą ISO i stopą w procentach; bez automatycznego zgadywania (zalecane)”. | CSV schema, parser, user instructions and tests. |
| 2026-11-29 | At each monthly reset, require a pre-start publication no older than 31 calendar days; reject an older selected value and show its date. | Prior-month calendar matching has different behavior at month ends; unlimited carry-forward could silently use stale rates. | “Wymagaj publikacji nie starszej niż 31 dni; starszą wartość odrzuć z podaniem daty (zalecane)”. | Monthly mapping, gap tests, GUI error. |
| 2026-11-29 | Store every import as an immutable hash-identified version and retain it until explicit user deletion. | Replacing the latest version could break reproducibility; path-only storage would fail after a CSV file moves. | “Każdy import jako niezmienna wersja z hashem; zachowuj do jawnego usunięcia przez użytkownika (zalecane)”. | SQLite migration, import/version list, deletion workflow and round-trip tests. |

## Phase 6 revision and deletion rules on 2026-11-29

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | At each monthly boundary choose the latest observation date whose publication was available before the boundary, then the latest available revision of that observation. | Taking the most recent publication event regardless of observation date could make a correction to an old value supersede a newer index value; rejecting every revised series would make valid history unusable. | “Najnowsza data obserwacji dostępna przed startem; dla tej daty ostatnia opublikowana korekta (zalecane)”. | Monthly selection and revision regression tests. |
| 2026-11-29 | Reject deletion of an imported series version while a saved historical scenario refers to it; deletion is allowed after the linked scenarios are removed. | Duplicating the full series in every scenario increases storage and complicates removal; deleting the only source would weaken reproducibility. | “Zablokuj usunięcie wersji do czasu usunięcia powiązanych scenariuszy (zalecane)”. | SQLite linkage, version-deletion workflow, GUI confirmation and tests. |

## Phase 6 post-audit rate-edit decision on 2026-11-29

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Editing a rate from an imported CSV converts the displayed rate path to a hypothetical path and removes its CSV-version binding. The original backtest remains reproducible if saved separately. | Locking imported rate rows would protect the source identity but prevent a direct what-if edit. Keeping the original observation label and hash after changing a value would falsely attribute the edited rate to the CSV. | “Zmiana tworzy ścieżkę hipotetyczną (zalecane)” in response to the post-audit choice. | Historical form, scenario provenance, save and export tests. |

## Phase 6 delivery instruction on 2026-11-29

The owner authorized the necessary remaining Phase 6 repairs, a delivery commit, and a push. This instruction does not approve automatic external retrieval or Phase 7, and the hosted exact-commit three-system gate is still required before marking Phase 6 complete.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Make necessary remaining Phase 6 corrections, commit the reviewed local scope, and push it for hosted verification. | A local-only worktree has no delivered SHA for the required hosted gate; publication without fresh review and checks could ship a provenance defect. | “zrob commit, push i nanies pozostale niezbedne zmiany”. | Phase 6 local files, fresh verification, reviewed staging, delivery commit, push, and exact-commit CI inspection. |

## Phase 7 scenario-template authorization on 2026-12-06

The owner first requested the next phase and then selected the scenario-template subset. This authorizes local implementation of that subset only. No staging, commit, push, other advanced feature, or phase closure is authorized.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-06 | Start Phase 7 with scenario templates only. | Other candidate features require separate product and financial decisions. | “zacznij od zakresu szablony scenariuszy”. | Phase 7 template planning, implementation, tests, and documentation. |
| 2026-12-06 | Let users create templates from their saved scenarios. | Built-in illustrative presets would require approved example assumptions and could appear to be a loan recommendation; doing both would expand this subset. | “Własne z zapisanych scenariuszy (zalecane)”. | Template source and local persistence. |
| 2026-12-06 | Apply a template as a new editable draft and require an explicit calculation before a new result appears. | Immediately saving a copied result would duplicate the existing history-copy workflow and could display a stale result as current. | “Nowy edytowalny szkic, potem Oblicz (zalecane)”. | Template application, unsaved-input protection, result invalidation, and GUI tests. |
| 2026-12-06 | Preserve the exact CSV-version link in templates made from historical scenarios and block deletion of that version while any such template exists. | Excluding CSV scenarios would narrow the feature; detaching their rates as hypothetical would lose source provenance. | “Zachowaj powiązanie CSV i chroń wersję (zalecane)”. | Template storage, historical draft calculation, rate-version deletion guard, and regression tests. |
| 2026-12-06 | Store only copied financial/form inputs and necessary CSV provenance in a template, excluding the previous result, schedule, and derived display state. | Copying the full saved snapshot would simplify reuse of existing validation but retain the old result and more personal data after the source scenario is deleted. | “Tylko wejścia i proweniencja CSV (zalecane)”. | Template codec, SQLite schema 8 payload, historical validation, and GUI draft application. |

## Phase 7 template delivery authorization on 2026-12-13

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-13 | Review and verify only the approved scenario-template subset, stage only the owner's exact 24-file list if every file is in scope and expected, then commit as `Phase 7 scenario templates`. Push requires a separate instruction after the commit SHA is reported. | A different file list requires a corrected proposal before staging; a local commit alone cannot satisfy the exact-commit hosted gate. | Explicit delivery request in this task. | Final template review, specified staging manifest, fresh checks, and delivery commit. |

## Phase 7 remaining-scope authorization on 2026-12-13

The owner approved the proposed closure contract after the scenario-template delivery: implement inflation-adjusted borrowing cost and present-value analysis using net borrowing cash flows, present them in the GUI and optional PDF/XLSX sections, and explicitly defer refinancing, Monte Carlo rates, advanced liquidity planning, saving versus overpaying, additional localization, and installers/release automation. The proposal excluded persistence of analysis parameters and default scenario ranking. This approval authorizes local implementation and documentation only; staging, commit, and push still require separate instructions. The owner subsequently approved the inclusive range from -99% to +100% for both user-entered annual effective rates, with explicit disclosure of negative-rate interpretation.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-13 | Implement the two time-value analyses within Phase 7 and explicitly defer the other six candidates. | Implementing every candidate would require additional financial, product, legal, and distribution conventions; closing the phase without explicit deferrals would leave scope ambiguous. | “zatiwerdzam” in response to the concrete eight-candidate closure proposal. | Phase 7 scope and acceptance. |
| 2026-12-13 | Use net borrowing cash flows for both analyses. | Discounting only interest and charge components does not represent the repayment timing of financed charges or the time value of principal; the selected net method may produce a negative value and must be labeled clearly. | “wartosc netto”. | Time-value formula, independent references, labels, and tests. |
| 2026-12-13 | Present both analyses in the GUI and optional PDF/XLSX report sections, without persisting analysis parameters or applying a default ranking. | A GUI-only result would be harder to share; persistence and ranking would require additional data migration and comparability policy. | “gui i pdf/xlsx” after the proposed no-persistence/no-ranking contract. | GUI workflow, reporting, and validation. |
| 2026-12-13 | Accept user-entered annual effective inflation and discount rates from -99% through +100%, inclusive, and explicitly explain negative-rate results. | Restricting both rates to 0% through +100% would exclude deflation and negative discount assumptions; rates at or below -100% make the discount factor nonpositive or undefined. | “Od -99% do +100%, z jawnym opisem (zalecane)”. | Input validation, financial conventions, GUI and report labels, boundary tests. |

## Existing UI redesign preferences and prompt on 2026-12-17

The following choices describe the owner's intended redesign of existing PySide6 functionality. This task authorizes a reusable prompt and its documentation, not product edits by the current agent or a new phase. The prompt can authorize local UI implementation only when the owner explicitly issues it to a future agent. Git staging, commit, and push remain separate actions.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-17 | Design for both first-time mortgage users and advanced scenario analysts, with a moderately dense primary dashboard, visually prioritized key facts, one simple chart, and advanced details in secondary views. Keep the presentation clear, simple, and minimalist. | A beginner-only wizard could slow repeated analysis; a permanently dense analytical cockpit could overwhelm first-time users. The selected hierarchy keeps an at-a-glance summary while preserving depth. Exact visual treatment remains a design choice to validate. | “obie grupy”; “pół-gęsty pulpit ... Plus prosty wykres. Bardziej zaawansowane funkcje i szczegóły w dodatkowych widokach”; “przejrzystość, prostotę i minimalizm”. | Existing desktop UI information hierarchy and visual direction. |
| 2026-12-17 | Plan a full redesign of navigation for existing functions, with reviewable alternatives before settling the information architecture. | Retaining all eleven top-level tabs requires less change but limits discoverability and width; a new hierarchy changes cross-view navigation and needs interaction regressions. | “pełna przebudowa nawigacji”. | Existing PySide6 navigation and future UI prompt. |

## 2026-12-17 — Local existing UI redesign choices

The owner explicitly issued `harness/context/ui-redesign-agent-prompt.md` as the current local task. These choices authorize presentation and navigation work on existing features only; they do not authorize staging, a commit, a push, or a new phase.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-17 | Use a grouped left navigation panel for the eleven existing destinations. | Four top workspaces preserve content width but add a second click for some views; a task home helps first use but adds return trips for analysts. The grouped panel keeps destinations directly visible while consuming horizontal width. | “A — lewy panel z grupami” in response to three reviewable maps in this task. | Desktop navigation. |
| 2026-12-17 | Target an 800×600 native window, including a usable compact presentation. | A 1024×768 native minimum would provide more room but exclude smaller displays and windows; the selected target requires responsive layout and scaling checks. | “800×600 także natywnie (rekomendowane)” in this task. | Desktop layout and validation. |

## 2026-12-19 — Local remediation and data-safety decisions

These owner replies authorize local implementation and verification only. They do
not authorize Git staging, commit, push, or a new phase. The Windows SQLite
journal's inherited directory ACL prompted a further owner decision for a
custom data directory, recorded below.

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-19 | Work on both existing UI/Windows-test remediation and local-data safety. | Either scope alone would leave the other audit finding open. | “Oba zakresy” in response to the scope question. | Existing UI corrections and local file/recovery policy. |
| 2026-12-19 | Use private local files and manual database copy/restore without application encryption. | OS-default permissions leave a database in a permissive directory exposed; application encryption introduces password, key-recovery, and migration policy. | “B — prywatne pliki i ręczna kopia/przywracanie (rekomendowane)”. | SQLite, report exports, desktop recovery workflow. |
| 2026-12-19 | Tighten new and existing databases and set an owner-only file ACL on Windows. | Protecting only new databases leaves historical files exposed; Windows `chmod` does not replace a DACL. | “Zaostrzyć dostęp do nowych i istniejących baz; na Windows ustawiać ACL właściciela (rekomendowane)”. | Database opening and private-file handling. |
| 2026-12-19 | Check a selected copy, require explicit replacement confirmation, and retain the prior database as a safety copy. | Direct overwrite could lose live data on a bad source or replacement failure; refusing all restore would leave recovery manual. | “Sprawdzić kopię, potwierdzić zastąpienie, zachować starą bazę jako kopię awaryjną (rekomendowane)”. | SQLite backup/restore and GUI confirmation. |
| 2026-12-19 | Keep the active Windows SQLite database and its journal in an owner-only application subdirectory, safely migrate an existing root database, and retain its original as a safety copy. | Tightening the entire configured root could change access to unrelated files; restricting only the main database could expose journal data through inherited directory ACLs. | “Użyć prywatnego podkatalogu i bezpiecznie przenieść istniejącą bazę (rekomendowane)”. | Windows default/custom data locations, migration, ACL and recovery tests. |

## 2026-12-20 — Restore-source parent links

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-20 | Reject a selected restore file that is a symlink; permit a regular file reached through a symlinked parent directory. | Rejecting every linked parent would also reject ordinary user-chosen directory aliases; permitting a linked selected file would bypass the documented restore-source rule. | “Dopuszczać katalogi nadrzędne będące dowiązaniami (Recommended)” in this remediation task. | Manual restore source validation and documentation. |

## 2026-12-22 — Standalone restore sources

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-22 | Accept only a standalone SQLite copy as a manual restore source; refuse a selected source with a `-journal`, `-wal`, or `-shm` sidecar. | An active source can have committed WAL state absent from its main file. Pinning only the main file would silently lose that state; accepting an active database would require a separately designed atomic way to bind SQLite to the selected source. | “Tylko samodzielna kopia (Recommended)” in this remediation task. | Manual restore validation, source snapshot, GUI refusal, and recovery documentation. |

## 2026-12-26 — Remediation delivery authorization

| Date | Decision | Alternatives and consequence | Owner approval | Affected area |
| --- | --- | --- | --- | --- |
| 2026-12-26 | Prepare a reviewed remediation commit and push it, with the exact-SHA three-system hosted gate checked afterward. | Leaving the verified work local would keep the earlier Windows-failed published SHA as the latest delivery; a commit without the exact-SHA gate cannot close delivery. Staging still requires the owner's exact-file approval under `AGENTS.md`. | “zajmij sie tym. masz zgode na commit i push”. | Reviewed UI and local-data remediation delivery. |
| 2026-12-26 | Stage only the 24 reviewed remediation files: `docs/{architecture,local-data-safety,ui-specification}.md`, `harness/{build-log,decision-log,status}.md`, `src/loansim/data/{backup,file_security,repository}.py`, `src/loansim/gui/{chart,historical_view,history_view,main_window,scenario_form,strings,template_view}.py`, `src/loansim/reporting/file.py`, and `tests/{test_data_backup,test_file_security,test_gui_backup,test_gui_form,test_gui_historical,test_gui_small_window,test_reporting_file}.py`. Leave `PROMPTS.md` and `harness/context/` changes outside this commit. | Staging every worktree change would include separate audit/prompt material; omitting a remediation module or test would make the delivery incomplete. | “Tak, stage tylko 24 pliki” in response to the exact manifest. | Exact Git staging scope for this remediation delivery. |
