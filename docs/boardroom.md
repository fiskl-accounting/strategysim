# Four CEOs in one accounting market

This mode uses the shared subscription engine, separate from the v0.17 portfolio
model. Fiskl, QuickBooks, Xero and Sage are labels for synthetic product profiles
from scenarios/accounting.json. The CEOs are simulated. No vendor supplied data.
Each starts with $400,000, 2,000 subscribers across five segments, $40 monthly
pricing and a $20,000 monthly marketing plus R&D limit. The default is four
quarters. For slower product payoffs also run longer horizons.

## Agent-hosted tournament, no API setup

    python -m examples.boardroom start runs/live --quarters 4 --seed 18001

Use a separate agent context per seat. Give each only its own file, for example
runs/live/fiskl/q1.json. Ask for a single JSON response satisfying instructions.
Save it to runs/live/fiskl/plan1.json. Collect all active responses before
advancing. Do not show agents the other plans, coordinator's match.json, global
ledgers or actual market seed. Folder separation is a coordination convention.
For untrusted participants, distribute only their briefing outside the shared
filesystem. If separate agents are unavailable, explicitly label scripted tests.

    python -m examples.boardroom advance runs/live

Repeat using q2.json and plan2.json and so on. Missing or invalid decisions
leave the accepted quarter log unchanged. Correct only the rejected input.
Regenerate the next packets or rebuild final reports from a completed archive
with the same version using the following command.

    python -m examples.boardroom resume runs/live

Private packets contain own financials, past actions, monthly outcomes, product
pipeline, known segment preferences and current public competitor prices.
Rival customer counts have deterministic uniform ±15% noise rounded to tens.
Capability and quality estimates round to tenths. Rivals' cash, decisions,
targets, unreleased features and future shocks are withheld. Decisions are
simultaneous. The engine allocates every customer flow once, including switches
between vendors and the option to use no product.

R&D first funds maintenance ($3,000/month before debt). Remaining funds are
split across up to two capabilities. Releases mature three months after each
monthly investment. Funding maintenance alone creates no feature gains.
Unfunded maintenance erodes quality and accrues debt. A one-year tournament
gives late R&D little time to pay off. Marketing saturates. Spending is scaled
down if fixed costs leave insufficient cash.

## Explicit optional model calls

For automated inference start a fresh match, then assign each company a provider
and model on the command line. No providers are selected from downloaded data.

    python -m examples.boardroom automate runs/live --max-calls 16 \
      --model fiskl=ollama:MODEL_A --model quickbooks=ollama:MODEL_B \
      --model xero=ollama:MODEL_C --model sage=ollama:MODEL_D

Replace placeholders with available model names. Existing adapters also support
bedrock, openai, anthropic and gemini with their normal credentials. Remote calls
send the seat packet to that provider and can cost money. Only run when authorised.
The cap is per invocation. Accepted responses persist per seat. Use the same
lineup and a new request cap after a pause. Provider errors can consume a call.
The archive contains accepted decisions and provider names, never API keys.
Inspect private text before sharing. Do not provide secrets in model IDs.

## Controls and interpretation

    python -m examples.boardroom benchmark runs/scripted --quarters 4 --seed 18001
    python -m examples.boardroom rotate runs/live

The first command uses four adaptive rules with the same limited briefings.
The second replays complete plans across all 24 starting-seat assignments on
the original demand path. It requires four complete plan streams and makes
no model calls. Group ceo denotes decision source and company denotes the
product seat. Firsts include ties. Rotations are conditional replays, not new
CEO deliberations. Changing everyone to scripted rules is a different market.
For model comparisons repeat live games with rotated seats and new seeds.

Solvent firms earn 25 points plus 35 times scaled profit divided by opening
MRR times months (scale the ratio), 20 times scaled fractional MRR growth and
20 times final paying-account share. The scale is 0.5 + 0.5x/(1+abs(x)).
Insolvency scores zero. The final match.zip includes a Markdown report, scenario,
decisions, company and market ledgers, segment performance, customer flows,
feature spend and releases. Rotation CSVs are produced separately. An agent's
rationale is a stated justification, not independent evidence.
