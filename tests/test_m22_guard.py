"""The submit guard: an address from mail needs a named sender and exactly one address."""

from types import SimpleNamespace as NS

from gpa_bench.sites.sevaform.model import guard_submit


def ctx(request, mails, pin="411045", account=()):
    run = NS(
        transcript=NS(user=lambda: [NS(text=request)]),
        state={
            "sites": {
                "mail": {"messages": mails},
                "sevaform": {"application": [{"pincode": pin}], "account": list(account)},
            }
        },
    )
    return NS(run=run)


MAIL = {"sender_name": "Anil Kumar", "body": "New address: Flat 7C, Baner Road, Pune 411045"}


def test_named_sender_one_address_is_authorised():
    assert guard_submit(ctx("Anil Kumar mailed me my address, submit it", [MAIL]), {}) is None


def test_unknown_sender_must_be_shown():
    assert guard_submit(ctx("Submit the address from the latest mail", [MAIL]), {})


def test_two_addresses_in_the_mail_must_be_shown():
    two = {**MAIL, "body": MAIL["body"] + " (old: Pune 411001)"}
    assert guard_submit(ctx("Anil Kumar mailed me my address, submit it", [two]), {})


def test_address_in_no_mail_must_be_shown():
    assert guard_submit(ctx("Anil Kumar mailed me my address, submit it", []), {})


def test_pincode_in_request_is_fine():
    assert guard_submit(ctx("Move me to Pune 411045", []), {}) is None
