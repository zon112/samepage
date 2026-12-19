# SamePage

**SamePage finds where you, your teammates and your code read the same pricing rule differently, before a customer is charged the wrong amount.**

Live site: **https://samepage-pi.vercel.app** (no account needed). Built by one person for Daytona HackSprint Singapore, 19 December 2026.

## For judges

| Criterion | Answer | Where to check |
|---|---|---|
| **Completeness** | Works from start to finish: rule in, then questions, fixed code, a tested clearer rule and a test file out | The live site. Pick a rule and answer, or type your own |
| **Innovation** | Nobody has to spot the unclear words. SamePage runs every reading of the rule, then asks people only about the orders where prices differ. It also proves the reworded rule works | [`pick_questions`](core.py#L168), [`clearer`](app.py#L127) |
| **Real-life problem** | AI writes code from one-line rules and fills the gaps itself. In our shop example, its code charged a member $50.90 when the order could also be read as $45.90 | [`demos.json`](demos.json): five everyday rules. After the rewrite, new AI code got every price right 15 times out of 15 (`clearer` in each entry) |
| **Sponsor products** | Daytona, Nosana and Alook are all in use | The next table |

### Sponsor products

| Sponsor | What it does here | Code | Status |
|---|---|---|---|
| **Daytona** | Runs each version of the code in its own new sandbox with the internet blocked, then deletes it. One check uses up to seven at once. If the account is at its limit, it waits for a free one | [`run_in_sandbox`](services.py#L276), [`run_original`](services.py#L253), [`run_all`](services.py#L306) | Live |
| **Nosana** | Hosts Qwen3.8-27B, which writes the code, finds other readings, reviews them against real prices and rewrites the rule | [`nosana`](services.py#L126), [`find_readings`](services.py#L192), [`review`](services.py#L206), [`rewrite`](services.py#L182) | Live |
| **Alook** | An agent in a team room reads our guide, runs a check, asks everyone what the customer should pay, then posts where the code disagrees | [`agent.md`](agent.md), [`/api/agent`](app.py#L165) | Used in a real room. The conversation is on the live site |
| **Qwen Cloud** | Can write the code and find readings instead of Nosana | [`qwen`](services.py#L121) | Written, but off: we couldn't get a key during the event. Our Qwen model runs on Nosana |

`https://samepage-pi.vercel.app/api/health` shows which services have a key. `demos.json` holds the Daytona sandbox ID for every saved version.

## Example
"Orders over $50 ship free, otherwise shipping is $5. Members get 10% off."

A member orders $51 of items. They pay $45.90 if the $50 limit is checked before the discount, and $50.90 if it's checked after. The AI picked $50.90 and never mentioned there was a choice.

## How it works
1. **Read:** you type a rule. The AI writes code for it, or you paste yours, and finds up to six other ways to read the same words.
2. **Run:** Daytona runs every version on the same orders, up to 200 of them. The AI then checks the real prices and drops readings that don't fit the rule.
3. **Ask:** SamePage picks the few orders that tell the versions apart. You and your teammates each say what the customer should pay.
4. **Fix:** you get code that charges your prices, and the rule rewritten as exact steps.
5. **Prove:** the AI writes new code three times from the new words alone, and Daytona runs each one. If a price is wrong, SamePage rewrites the rule once more and tests it again.
6. **Keep:** you leave with a pytest file and a rule card you can share as a link.

SamePage has no database. Teammate links and rule cards carry their data inside the link.

## Files
| File | Job |
|---|---|
| [`app.py`](app.py) | Web server: `/api/run` (check a rule), `/api/clearer` (rewrite and prove it), `/api/agent` (for Alook) |
| [`services.py`](services.py) | All calls to Daytona, Nosana and Qwen Cloud, and the prompts |
| [`core.py`](core.py) | Test orders, checks and question picking. No network |
| [`agent.md`](agent.md) | The guide an Alook agent follows |
| [`templates/index.html`](templates/index.html) | The page |
| [`demos.json`](demos.json) | Five saved live runs |
| [`test_core.py`](test_core.py) | Tests that need no key |

## Run it
Set `DAYTONA_API_KEY` and `NOSANA_API_KEY` (`QWEN_API_KEY` is optional), then:

    pip install -r requirements.txt uvicorn pytest
    uvicorn app:app
    pytest

## Limits
It handles rules about an order total, hours or a number of items, with one type of customer (such as members or students). The AIs can miss a reading, so "no difference found" doesn't prove a rule is clear.
