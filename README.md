# SamePage

You, your teammate and your code can all read one pricing rule differently. SamePage shows where, before a customer is charged the wrong amount.

Built for Daytona HackSprint Singapore, 19 December 2026.

## How it works
1. You type a rule, such as "Orders over $50 ship free, otherwise shipping is $5. Members get 10% off."
2. Qwen Cloud writes the code (or you paste yours) and finds up to three other readings. A separate model on Nosana looks for three more. If no Qwen Cloud key is set, Nosana does both jobs.
3. Daytona runs every version in its own offline sandbox on the same orders (up to 200).
4. The AI checks the real prices and throws out readings that don't fit the rule.
5. SamePage picks a few orders that tell the remaining versions apart and asks each person what the customer should pay.
6. You see people and code side by side, with corrected code, a rule card you can share as a link, and a pytest file to keep it fixed.

Nothing is stored. Teammate links and rule cards carry their data inside the link.

## In a team chat
An agent in an Alook room can read `/agent.md`, send a rule to `/api/agent` and ask everyone in the room what the customer should pay. We tested this with a Claude Code agent in Alook.

## Files
| File | Job |
|---|---|
| `app.py` | Web server and the `/api/run` flow |
| `services.py` | Qwen Cloud, Nosana and Daytona |
| `agent.md` | Guide that lets an agent, for example in an Alook room, use SamePage |
| `core.py` | Test orders, checks and question picking |
| `templates/index.html` | The page |
| `demos.json` | Five ready-made rules with results saved from live runs |

## Run it
Set `DAYTONA_API_KEY`, `NOSANA_API_KEY` and, optionally, `QWEN_API_KEY`, then:

    pip install -r requirements.txt uvicorn
    uvicorn app:app

## Limits
Rules about an order total, hours or a number of items, with one customer group (such as members or students). The AIs can miss a reading, so "no difference found" doesn't prove a rule is clear.
