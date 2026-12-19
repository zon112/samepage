# SamePage

[![Tests](https://github.com/zon112/samepage/actions/workflows/tests.yml/badge.svg)](https://github.com/zon112/samepage/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**SamePage finds where you, your teammates and your code read the same rule differently. It starts with pricing rules, before a customer is charged the wrong amount.**

Live site: **https://samepage-pi.vercel.app** (no account needed). Built by one person for Daytona HackSprint Singapore, 19 December 2026. Open source under the [MIT License](LICENSE).

## For judges

| Criterion | Answer | Where to check |
|---|---|---|
| **Completeness** | Works from start to finish: rule in, then questions, fixed code, a tested clearer rule and a test file out | The live site. Pick a rule and answer, or type your own |
| **Innovation** | Nobody has to spot the unclear words. SamePage runs every reading of the rule, then asks people only about the orders where prices differ. It also proves the reworded rule works | [`pick_questions`](core.py#L185), [`clearer`](app.py#L129) |
| **Real-life problem** | AI writes code from one-line rules and fills the gaps itself. In our shop example, its code charged a member $50.90 when the order could also be read as $45.90 | [`demos.json`](demos.json): five everyday rules. After the rewrite, new AI code got every price right 15 times out of 15 (`clearer` in each entry) |
| **Sponsor products** | Daytona, Nosana and Alook are in use. Qwen Cloud is built and waiting for a key | The next table |

### Sponsor products

| Sponsor | What it does here | Code | Status |
|---|---|---|---|
| **Daytona** | Runs each version of the code in its own new sandbox with the internet blocked, then deletes it. One check uses up to seven at once. If the account is at its limit, it waits for a free one | [`run_in_sandbox`](services.py#L290), [`run_original`](services.py#L267), [`run_all`](services.py#L320) | Live |
| **Nosana** | Hosts Qwen3.8-27B, which writes the code, finds other readings, reviews them against real prices and rewrites the rule | [`nosana`](services.py#L140), [`find_readings`](services.py#L206), [`review`](services.py#L220), [`rewrite`](services.py#L196) | Live |
| **Alook** | An agent in a team room reads our guide, runs a check, asks everyone what the customer should pay, then posts where the code disagrees. The guide also lets it rewrite the rule and test the new wording | [`agent.md`](agent.md), [`/api/agent`](app.py#L173) | Used in a real room. The conversation is on the live site |
| **Qwen Cloud** | Writes the code and finds the first three readings, while Nosana gives a second opinion | [`qwen_cloud.py`](qwen_cloud.py), [`qwen_demo`](services.py#L126) | **Built, not connected.** We couldn't get a key during the event, so Nosana does both jobs for now. `/api/qwen-demo` runs the same code with a labelled stand-in |

`https://samepage-pi.vercel.app/api/health` shows which services have a key. `demos.json` holds the Daytona sandbox ID for every saved version.

### How it works with Qwen Cloud
Setting `QWEN_API_KEY` switches every check to this, with no other edits:
1. `write_code` asks Qwen Cloud for the code instead of Nosana.
2. `find_readings` asks Qwen Cloud for three readings, and the AI on Nosana for three more without seeing Qwen's.
3. Daytona runs all seven versions, as it does today.

This has never run against the real service. Until we have a key, https://samepage-pi.vercel.app/api/qwen-demo and `tests/test_qwen.py` run it with a stand-in that sends saved answers in Qwen Cloud's format.

## Example
"Orders over $50 ship free, otherwise shipping is $5. Members get 10% off."

A member orders $51 of items. They pay $45.90 if the $50 limit is checked before the discount, and $50.90 if it's checked after. The AI picked $50.90 and never mentioned there was a choice.

## Why not just ask an AI chatbot?
- **A chatbot can say a rule is vague. It can't say how your teammate reads it.** SamePage asks each person separately and compares their answers with the code's.
- **It runs the code.** Every reading is priced on the same orders in Daytona, so a difference is a fact, not an opinion.
- **It checks its own fix.** Adding one explaining sentence to each of our five rules got 9 of 15 new versions right. Rewriting each rule as steps got 15 of 15, and SamePage runs that test for your rule too.

## The bigger idea
Any rule written in plain words can be coded wrongly: refunds, leave days, late fees, who gets access. AI now writes that code and fills in the gaps without saying so.

The method doesn't depend on prices: run every reading on the same cases, ask people only where the answers differ, then prove the new wording works. Pricing is the first use, and the only one that works today. A new kind of rule would need its own test cases (`build_orders` in `core.py`) and its own question wording.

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
| [`services.py`](services.py) | All calls to Daytona and Nosana, and the prompts |
| [`qwen_cloud.py`](qwen_cloud.py) | Qwen Cloud: the real request code, plus a stand-in for use without a key |
| [`core.py`](core.py) | Test orders, checks and question picking. No network |
| [`agent.md`](agent.md) | The guide an Alook agent follows |
| [`templates/index.html`](templates/index.html) | The page |
| [`demos.json`](demos.json) | Five saved live runs |
| [`tests/`](tests) | Tests that need no key. Run `pytest` |

## Run it
Set `DAYTONA_API_KEY` and `NOSANA_API_KEY` (`QWEN_API_KEY` is optional), then:

    pip install -r requirements.txt uvicorn pytest
    uvicorn app:app
    pytest

## Limits
It handles rules about an order total, hours or a number of items, with one type of customer (such as members or students). The AIs can miss a reading, so "no difference found" doesn't prove a rule is clear.

## License
[MIT](LICENSE). Anyone can use, change and share this code.
