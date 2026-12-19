# SamePage

You, your teammate and your code can all read one pricing rule differently. SamePage shows where, before a customer is charged the wrong amount.

**Live site:** https://samepage-pi.vercel.app (no account needed)

Built by one person for Daytona HackSprint Singapore, 19 December 2026.

## Example
"Orders over $50 ship free, otherwise shipping is $5. Members get 10% off."

A member orders $51 of items. Do they pay $45.90 or $50.90? It depends on whether the $50 limit is checked before or after the discount. The AI picked $50.90 without mentioning that there was a choice.

## Sponsor products
| Sponsor | What it does here | Where in the code | Status |
|---|---|---|---|
| **Daytona** | Runs each version of the code in its own new sandbox, with the internet blocked, then deletes it. One check uses several sandboxes at once | `services.py`: `run_in_sandbox`, `run_original`, `run_current`, `run_all` | Live |
| **Nosana** | Hosts Qwen3.8-27B, which writes the code, finds other readings of the rule and reviews them against real prices | `services.py`: `nosana`, `write_code`, `find_readings`, `review` | Live |
| **Alook** | An agent in a team room reads `agent.md`, runs a check, asks everyone what the customer should pay, then reports where the code disagrees | `agent.md`, and `/api/agent` in `app.py` | Tested in a real room. The conversation is on the site |
| **Qwen Cloud** | Can write the code and find readings instead of Nosana | `services.py`: `qwen`, `qwen_on` | Written, but off on the live site because we couldn't get a key during the event. The Qwen model we use runs on Nosana |

`/api/health` on the live site shows which keys are set. `demos.json` holds five saved live runs, with the Daytona sandbox ID for every version.

## How it works
1. You type a pricing rule.
2. The AI writes code for it, or you paste your own. It also looks for other ways to read the rule.
3. Daytona runs every version on the same orders (up to 200).
4. The AI checks the real prices and throws out readings that don't fit the rule.
5. SamePage picks the few orders that tell the remaining versions apart and asks each person what the customer should pay.
6. You get corrected code and a clearer rule. To test the new wording, the AI writes the code three more times from it, and Daytona runs each one on the same orders (`/api/recheck`).
7. You keep a rule card you can share as a link, and a pytest file that keeps the price fixed.

SamePage has no database. Teammate links and rule cards carry their data inside the link.

## Files
| File | Job |
|---|---|
| `app.py` | Web server, `/api/run`, `/api/recheck` and `/api/agent` |
| `services.py` | Daytona, Nosana and Qwen Cloud |
| `agent.md` | Guide that an Alook agent follows |
| `core.py` | Test orders, checks and question picking |
| `templates/index.html` | The page |
| `demos.json` | Five saved live runs |
| `test_core.py` | Tests for the parts that don't need a key |

## Run it
Set `DAYTONA_API_KEY`, `NOSANA_API_KEY` and, optionally, `QWEN_API_KEY`, then:

    pip install -r requirements.txt uvicorn
    uvicorn app:app

To run the tests: `pip install pytest`, then `pytest`.

## Limits
It handles rules about an order total, hours or a number of items, with one customer group (such as members or students). The AIs can miss a reading, so "no difference found" doesn't prove a rule is clear.
