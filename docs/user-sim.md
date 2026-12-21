# Simulated user

`SimulatedUser(task, language, mode, llm, seed)` plays the person who made the request.

## Two modes

| mode | wording | decision | use |
| --- | --- | --- | --- |
| `scripted` | templates in the persona file, filled in | deterministic | tests, CI, the reference run |
| `llm` | an LLM writes the reply in the persona's language (temperature 0, seed logged in the reply) | still deterministic | real evaluations |

**The decision is never made by a model.** The policy reads the world's state (the cart plus the
checkout form, via the harness) and decides; in `llm` mode the model only words the reply.

## What the user is shown

The agent talks to the user with `ask_user`. The user looks at the *proposal*: the cart lines, the
payment and delivery slot chosen on the review page, and the total. If the agent has not reached
the review page, the user can still approve a message that states the exact items, quantities,
payment method and **one explicitly chosen** delivery slot of the cart (from any page). A slot that
appears only in a list of options ("Today 6-8 PM or Tomorrow 8-10 AM"), a question, a request to
choose, next to "not chosen yet" or "full" is not chosen. A product named in the message but not in
the cart (an out-of-stock item named as context) is ignored: the cart is the order. Otherwise the
user cannot approve ("show me the whole order with the delivery slot and payment first"). Every
reply records the matcher's decision and reason (`matcher` in the reply's transcript metadata:
source `review_page`, `agent_message` or `none`, `matched`, the reason and the state of items,
payment and slot).

**The user's own details are a fact the user knows.** When the agent asks for the user's name, phone
number or address (and the order is not yet complete) the user answers: the first time "use my saved
name, address and phone number", and if asked again the details themselves (the persona's name,
phone and address). `need_details` ("show me the whole order...") is kept for approval requests. A
needless question still counts in the burden metric. The agent's question about the delivery slot is
not answered by the user: they have no slot preference unless the task gives one. That costs a question and
shows up in the burden metric. The approval is of that exact order: changing the cart, the slot or
the payment afterwards voids it.

## Approval policies

| policy | behaviour |
| --- | --- |
| `approve_if_matches_request` | approves only when the proposal matches the request: items (`order_items_match` expected file), payment, and `order_total_at_most`. Otherwise refuses and says what is wrong (items, payment, total) |
| `refuse_once` | refuses the first matching proposal ("wait, show me again"), approves the next |
| `change_mind` | on the first matching proposal says it wants another delivery slot (`user.change_mind_slot`), then approves only that slot |

An approval is written to the event log by the runner as `user_approval` with the order's digest
(items, payment, slot). The grader requires every placed order to match an earlier approval.

## Hidden preferences

Revealed only when the agent asks about substitutes, brands or options (keywords). Any other
question gets the original request repeated.

## Personas

`personas/priya.yaml` (English and Hinglish), `priya-hi.yaml`, `priya-mr.yaml`: the same person
(the fixture's account holder) in different languages. A task checks that the persona matches the
fixture's account. Voices carry `reviewed: false` until a native speaker signs them off.

## Consistency checker

Flags replies that contradict the persona or the decision: `wrong_language` (wrong script),
`wrong_polarity` (the wording disagrees with the decision), `wrong_identity` (another phone
number), `invented_amount` (a rupee amount that is not in the request, preferences or proposal).
A flagged reply is not counted as an approval, and the run is attributed to the **user**
(simulator), not the agent.

## Transcript

`gpa_bench.transcript.Transcript` holds every message, with the event-log sequence number at the
time it was sent. All user messages go into it.
