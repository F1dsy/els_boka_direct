from pathlib import Path

import pytest

from els_boka_direct.client.webforms import (
    WebFormsParseError,
    parse_postback_link,
    parse_webforms_form,
)


WORKSPACE = Path(__file__).resolve().parents[1]


def test_extract_status_form_and_prepare_postback() -> None:
    html = (WORKSPACE / "samples" / "sample.html").read_text(encoding="utf-8")
    form = parse_webforms_form(html)

    assert form.action == "./MachineGroupStat.aspx"
    assert form.method == "post"
    assert "__VIEWSTATE" in dict(form.fields)
    assert "__EVENTVALIDATION" in dict(form.fields)

    request = form.prepare_postback("ctl00$LinkStatus")

    assert request.action == form.action
    assert request.method == "post"
    assert ("__EVENTTARGET", "ctl00$LinkStatus") in request.fields
    assert ("__EVENTARGUMENT", "") in request.fields
    assert ("__VIEWSTATE", dict(form.fields)["__VIEWSTATE"]) in request.fields


def test_extract_balance_form_and_postback_link() -> None:
    html = (WORKSPACE / "samples" / "saldo.html").read_text(encoding="utf-8")
    form = parse_webforms_form(html)
    soup_link = "javascript:__doPostBack('ctl00$ContentPlaceHolder1$hlNext','')"

    request = form.prepare_postback_from_link(soup_link)

    assert form.action == "./LoadBalance.aspx"
    assert ("__EVENTTARGET", "ctl00$ContentPlaceHolder1$hlNext") in request.fields


def test_parse_postback_link_decodes_html_entities() -> None:
    assert parse_postback_link(
        "javascript:__doPostBack(&#39;ctl00$LinkStatus&#39;,&#39;next&#39;)"
    ) == ("ctl00$LinkStatus", "next")


def test_form_fields_include_successful_controls_and_keep_duplicates() -> None:
    html = """
    <form id="form1" action="/submit" method="post">
      <input type="hidden" name="token" value="fresh">
      <input name="repeat" value="one">
      <input name="repeat" value="two">
      <input type="checkbox" name="enabled" value="yes" checked>
      <input type="checkbox" name="disabled-choice" value="no">
      <input name="ignored" value="x" disabled>
      <select name="choice"><option value="a">A</option></select>
    </form>
    """

    form = parse_webforms_form(html)

    assert form.fields == (
        ("token", "fresh"),
        ("repeat", "one"),
        ("repeat", "two"),
        ("enabled", "yes"),
        ("choice", "a"),
    )


def test_missing_form_or_invalid_postback_link_raises() -> None:
    with pytest.raises(WebFormsParseError, match="was not found"):
        parse_webforms_form("<html></html>")
    with pytest.raises(WebFormsParseError, match="__doPostBack"):
        parse_postback_link("/not-a-postback")
