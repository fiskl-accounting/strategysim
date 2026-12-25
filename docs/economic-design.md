# Economic engine specification

The base model below applies when the scenario omits `economics`. See [v0.5 extensions](economics-v05.md) for the updated accounting and choice equations.

## Purpose and principles
Simulate an existing competitive subscription market. All companies make decisions based on the same opening state; the engine resolves outcomes jointly. Economics are explicit and testable; do not use LLM text as a source of revenue or customer counts. Time step: calendar-like simulation month, monetary unit: USD. Customers are expected-value cohort masses, which may be fractional. No separate stochastic draw for individual customers yet.
In capability scenarios, [segment-specific product fit](accounting.md) replaces scalar quality in choice and renewal. R&D gains are split across capabilities. The original scalar equations below still apply to legacy scenarios.

## State and inputs
- Segment: outside population and nonnegative growth rate; rate of active search; incumbent review rate; involuntary loss; price/quality sensitivity; incumbent preference; outside weight.
- Company: opening cash; one blended subscription price; opening subscriber cohort per segment; initial quality [0,1]; segment visibility (search weight); monthly fixed and per-account service costs; discretionary marketing and R&D; scales for diminishing returns.
- Company state: cash, current price, current quality, active/insolvent, delayed R&D pipeline.
- Policy actions: monthly price >0, marketing >=0, R&D >=0. Reject missing/extra active company decisions, invalid numbers and discretionary spending beyond opening cash less fixed costs. Fixed obligations can still create a funding shortfall; no credit is created.
## Monthly mechanics
1. Record all opening company and market states; validate all decisions before mutation.
2. Add due R&D increments to quality (capped at 1). Apply new prices. Put new R&D increments into pipeline due at t+delay. Increment = efficiency * ln(1 + R&D / R&D scale).
3. Add new accounts to outside population: population * monthly growth * (1 + seeded uniform shock). Existing outside population and arrivals qualify for search. The rest stays outside.
4. For each segment, allocate searching outside accounts by a logit choice model with log-weight:
   u_j = ln(visibility_j) - price_sensitivity * ln(price_j / reference_price) + quality_sensitivity * quality_j + marketing_elasticity * ln(1 + marketing_j / marketing_scale_j).
   Outside alternative: u_o = ln(outside_weight). Softmax over all active vendors and outside.
5. For each opening customer cohort, involuntary churn goes outside. Of remaining subscribers, non-reviewers stay. Reviewers choose by the same model, but incumbent visibility is 1 (they know their vendor) and its weight gets a switching bonus. An involuntary cancellation does not re-enter this month's search. Each opening account participates in at most one transition.
6. Bill customers held after choices for a full month at current price. Revenue = billable customers * price. Costs = fixed + billable customers * per-account cost + marketing + R&D. Closing cash = opening cash + receipts - costs.
7. If closing cash is negative, mark terminal insolvency, clear pipeline, transfer customers to outside and set closing MRR to zero. Negative cash denotes unmet funding need, not an actual overdraft. No rescue financing or re-entry in v0.2.
8. Record flows and market balances. Closing MRR = closing active accounts * price (not necessarily the period revenue at insolvency).
## Accounting invariants
- Total segment accounts after allocation and after insolvency = opening population + entrants; outside is explicit.
- Each company's closing count = opening + acquired - lost.
- Closing cash reconciles exactly up to floating-point tolerance; no fabricated valuation or equity creation.
- One company's market acquisition cannot duplicate someone else's account. Competitors share finite demand. Sorted stable IDs and seed ensure order independence and reproducible runs on same runtime.
## Why this architecture
Opening subscriptions carry over each month. Only accounts that reconsider their vendor or leave can change provider. Existing customers know their own vendor, so its low visibility to prospects does not penalise renewal. Visibility still strongly affects growth.
## Simplifications / unresolved economic design
- One blended price per company (not actual Solo/Pro/Prime pricing, plan cohorts, discounts or annual billing). Account is not necessarily a seat or customer firm.
- Identical segments across all companies initially; no geographic boundaries or partner/ accountant distribution. Outside includes nonbuyers and unmodelled alternatives; no separate legacy competitor.
- Fractional expected-value cohorts and same-month billing; cash accrual, tax, debt, fundraising, payment failure, invoices, credit, refunds, payroll hiring and acquisitions are absent.
- Capability scores accumulate with delayed R&D. Labour constraints, reliability and depreciation remain future work. Marketing effects are immediate and temporary, no distribution stock or channel CAC.
- No demand contraction; shock only affects positive entrants. No external events, no timeline of objective KPIs. The [quarterly CEO interface](quarterly.md) supplies perfect public price, capability and count proxies. Realistic observation noise comes later.
- Price sensitivity, outside weight, visibility, switching bonus and R&D scale are made-up assumptions until estimated.
## Next milestones
1. Design segment-by-plan customer stocks and switching matrices, price elasticity and observed conversion rates. Use observed aggregate MRR, paid counts, plan mix, churn and spend privately. Validate fit out-of-sample; model uncertainty as ranges, not point predictions.
2. Baseline policies: cost control, growth, differentiation; compare one controlled change across common seeds. Add replayable structured actions and public/ private observation permissions.
3. Provider-neutral LLM adapter producing validated decisions, with bounded costs and model/prompt versioning. Same model first to isolate strategic choices; swap providers to compare decision quality only after calibration.
4. Feature roadmap and lagged development, segmented marketing channels, better churn, annual contracts, hiring and funding and deeper tournaments.
5. GitHub release with synthetic scenarios, CI tests and contribution guidelines; never publish the private company configurations.
