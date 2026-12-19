# SamePage for agents

Use this when someone in the room shares a pricing rule, or asks whether code charges the right amount.

1. Send the rule. It takes about 10 seconds.

       curl -s SITE/api/agent -H "Content-Type: application/json" -d '{"rule": "Orders over $50 ship free, otherwise shipping is $5. Members get 10% off."}'

   To check code that already exists, add "code" with a Python function called price(amount, member).

2. The reply lists a few questions. `amount` is an order total, a time or a number of things, as `amount_is` says. `in_group` says whether the customer belongs to `customer_group`.

3. Post the text in `post_this_first`. It asks everyone what the customer should pay. Ask privately if you can, so people don't copy each other. Don't show the code's answer yet.

4. Post a short table: one row for each question, one column for each person and one for the code.

5. If people disagree, ask the owner of the rule to decide. Then find the reading whose `prices` match the owner's answers, and share its `meaning` and `code`.

6. Offer to fix the rule for good. Save this as `clearer.json`, with the matching reading's `code` and one line for each answer the owner gave:

       {"rule": "the original rule", "code": "def price(amount, member): ...", "examples": ["A member orders $51 of items: they pay $45.90."]}

   Then send it. It takes about 15 seconds.

       curl -s SITE/api/clearer -H "Content-Type: application/json" -d @clearer.json

   The reply has `clearer`, the rule rewritten as exact steps, and `tries`, where an AI wrote new code from those steps and ran it on the same orders. Post `clearer`. If every `wrong` is 0, say that the new wording was tested and every price came out right. If not, say how many orders were still wrong.

If `questions` is empty, say that no difference was found. That does not prove the rule is clear.
