# Second Thought

**Think twice before you trade.**

Second Thought is an AI decision journal for beginner and intermediate investors. Before you buy or sell, you write down why. It spots the bias in your reasoning, brings you the information a careful investor would check, and lets you decide with your eyes open.

It never tells you what to buy or sell.

*Formerly Investment Bias Detector.*

> 🚧 **Work in progress.** The bias analyzer, its evaluation, the decision journal, company data from SEC filings and the first checklist cards and the card-builder agent that picks their data work today. Its subagents and the sector explorer are being built. See the [roadmap](#roadmap).

## Why

Most investing mistakes aren't caused by a lack of information. They come from skipped steps: buying because everyone else is, holding a loser to avoid "making the loss real," calling a stock cheap because it used to cost more. Second Thought doesn't predict prices. It slows you down at the moment it matters and shows you what you skipped.

## A quick look

You write:

> *"Everyone is posting their NVDA gains and it's up 12% this week. I need to get in before earnings or I'll miss the move."*

Second Thought answers:

> **Bias: FOMO** · *"I need to get in before earnings or I'll miss the move"*
>
> ▸ Thesis\
> ▸ **Research** · revenue up 6 quarters in a row · earnings in 6 days ⚠\
> ▸ **Valuation** · P/E 52, similar companies 31 ⚠\
> ▸ Invalidation\
> ▸ **Time horizon** · not mentioned in your note ⚠\
> ▸ Position size\
> ▸ Opportunity cost
>
> ⏱ 40 seconds on this decision · your usual: 4 minutes

*Numbers are illustrative.*

## What it does

- **Explore a sector.** Not sure what to look at? Pick an industry and compare companies side by side on key figures from their reports, with a link to each full report.
- **Spot the bias.** Your note is checked for FOMO, overconfidence, anchoring and loss aversion. Every flag quotes the exact words that triggered it.
- **Check all 7 steps.** Thesis, research, valuation, invalidation, time horizon, position size and opportunity cost. Each card shows the data first, adapted to the company (a bank is judged differently from a chip maker), with a short "how to read it" line.
- **Trust the news.** Headlines are labeled *confirmed*, *single source*, *rumor* or *old news*, so you know what you're reacting to.
- **See your patterns.** Over time, Second Thought shows which biases repeat in your decisions and how much time you spend researching before you act.

## How it works

```mermaid
flowchart TD
    S1([I want to explore a sector]) --> T["Sector table<br/><i>key report figures, sortable, report links</i>"]
    T --> PICK([Pick a stock])
    S2([I have a stock in mind]) --> NOTE
    PICK --> NOTE["Write a decision note<br/><i>why buy or sell?</i>"]

    NOTE --> A["Bias analyzer<br/><i>bias, evidence, checks the note covers</i>"]
    A --> CB["Card-builder agent<br/><i>picks the right data for this company,<br/>asks subagents for peers, news<br/>and news checking</i>"]
    CB <--> V["Validator<br/><i>checks every card, sends errors back</i>"]
    CB --> CARDS["7 checklist cards<br/><i>closed at first, one-line summary each</i>"]

    CARDS --> READ([User opens cards, reads reports])
    READ --> DEC{"Proceed, change<br/>or cancel"}
    DEC --> J[("Journal<br/><i>note, decision, research time</i>")]
    J --> P["Profile<br/><i>biases, research time, behavior over time</i>"]

    classDef ai fill:#EEEDFE,stroke:#534AB7,color:#26215C
    classDef code fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    classDef user fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    class A,CB ai
    class T,V,CARDS,J,P code
    class S1,S2,PICK,NOTE,READ,DEC user
```

Green is what you do, purple is AI, gray is code.

### Under the hood

One main agent builds the cards. It hands focused jobs to three subagents: one finds comparable companies, one finds news, and one checks whether that news is recent and backed by other sources or official SEC filings. A validator checks every card before you see it.

```mermaid
flowchart TD
    U([User]) --> UI["Streamlit app"]
    UI --> PL["Pipeline<br/><i>runs the steps in order</i>"]
    PL <--> SB[("Supabase<br/><i>login, notes, decisions, card views</i>")]

    PL --> AN["Bias analyzer<br/><i>one Gemini call</i>"]
    PL --> CB

    subgraph LC["LangChain agents"]
        CB["Card-builder<br/><i>main agent</i>"]
        PA["Peer agent<br/><i>subagent</i>"]
        NA["News agent<br/><i>subagent: finds news</i>"]
        F["News filters<br/><i>code: date, duplicates, source list</i>"]
        NC["News checker<br/><i>subagent: verifies news</i>"]
        CB --> PA
        CB --> NA
        NA --> F
        F --> NC
    end

    CB --> TOOLS["Data tools<br/><i>SEC report figures, yfinance prices,<br/>ratios calculated by our code</i>"]
    CB <--> V["Validator<br/><i>runs on every submitted card</i>"]
    PA --> IND["Industry lists<br/><i>yfinance</i>"]
    NA --> NEWS[News search]
    NC --> NEWS
    NC --> SECF["SEC filings<br/><i>8-K official events</i>"]

    classDef ai fill:#EEEDFE,stroke:#534AB7,color:#26215C
    classDef code fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    class AN,CB,PA,NA,NC ai
    class UI,PL,SB,TOOLS,IND,NEWS,V,F,SECF code
    style LC fill:none,stroke:#534AB7,stroke-dasharray:5 5
```

These diagrams show the target design. The [roadmap](#roadmap) shows what's built.

## Ground rules

- **Numbers come from code, never from the AI.** The agents only pick from a fixed menu of data, like "P/E" or "latest yearly report." Code fills in every number, so the AI has nowhere to write one.
- **Ask, don't advise.** No buy, sell or hold. No "this stock is overvalued."
- **Every flag has proof.** A bias is only flagged with a quote from your own note.
- **Measured, not guessed.** Every AI part is tested against labeled data and compared with a simpler baseline.

## Does the bias detection work?

Tested on 82 real retail-investor posts from r/WallStreetBets. Labels were suggested by a different AI model, then reviewed and corrected by hand under a written [annotation guideline](docs/annotation_guideline.md):

| Model | Macro-F1 | Latency (median) |
| :--- | ---: | ---: |
| TF-IDF + logistic regression (baseline) | 0.433 | 0.03 ms |
| Gemini 3.5 Flash Lite | **0.644** | 1.7 s |

The model made no invented quotes, and 2 of 246 generated questions were flagged as advice. Full results are in `data/results/`. Re-run everything with `python -m src.eval.run`.

## Try it

```bash
pip install -r requirements.txt
cp .env.example .env              # add your Gemini API key and your name + email for SEC
streamlit run app.py
```

No API key? Try the demo with a fictional portfolio:

```bash
streamlit run app.py -- --demo
```

<details>
<summary>Rebuilding the labeled dataset</summary>

The raw WSB files go in `data/raw/` (git-ignored, see [data/SOURCES.md](data/SOURCES.md)). Then:

```bash
python -m src.data.sample pilot      # 50-post pilot
python -m src.data.sample main       # 320-post main sample
python -m src.data.sample topup      # 140-post top-up for rare biases
python -m src.data.labels validate   # check labels against the guideline
python -m src.data.labels export     # write data/labels/ (IDs + labels, no text)
pytest
```

The same seed always produces the same samples.

</details>

## Roadmap

| | |
| :--- | :--- |
| ✅ | Labeled dataset, bias analyzer and evaluation |
| ✅ | Decision journal and behavior metrics |
| ✅ | Company search, report figures from SEC filings, prices, and P/E, P/S and P/B calculated by our code |
| ✅ | Checklist cards and their validator: valuation and research cards with data, the other 5 coming |
| ✅ | Card-builder agent (LangChain) picks the data for the valuation and research cards |
| 🔜 | Subagents for the card builder: peers, news, news checking |
| 🔜 | Sector explorer |
| 🔜 | Supabase with login, research-time tracking and your profile |
| 🔜 | Single agent vs. multi-agent: which works better, measured |
| Later | Tracking how decisions turned out · Turkish stocks (BIST) |

## Tech stack

Python · Gemini · LangChain · Streamlit · Supabase · pandas · scikit-learn · Pydantic · yfinance · SEC EDGAR

## License

Code is MIT. Labels and the annotation guideline are CC-BY-4.0. Source posts are not redistributed; see [data/SOURCES.md](data/SOURCES.md).
