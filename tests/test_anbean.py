"""Anbean Kampüs cards: closed events and dates without a year."""
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from bs4 import BeautifulSoup

from scraper import common, sources
from scraper.run import is_active

CLOSED_TEXT = "Maalesef bu etkinliğin kayıt dönemi sona ermiştir."


def card(start="21 Ekim", end="06 Aralık", deadline="12 Ekim", button="Detaylı Bilgi", passive=False):
    items = "".join(
        f'<div class="mini-eventCard-dateItem"><span>{k}</span><span>{v}</span></div>'
        for k, v in (("Başlangıç Tarihi", start), ("Bitiş Tarihi", end), ("Son Başvuru", deadline)) if v
    )
    cls = "btn-primary btn-primary--passive" if passive else "btn-primary"
    return (
        '<div class="mini-eventCard"><a href="/code-prix/"></a><h6>Code Prix</h6>'
        '<div class="mini-eventCard-headerType"><span>Hackathon</span></div>'
        f'{items}<button class="{cls}"><span>{button}</span></button></div>'
    )


def detail(start=None, end=None, deadline=None, label="Son Başvuru Tarihi", body=""):
    box = '<div class="eventDetail-rs-ie-rightWrapper"><span>{}</span>{}</div>'
    out = f"<p>{body}</p>"
    if start:
        out += box.format("Etkinlik Başlangıç / Bitiş Tarihleri", f"<span>{start}</span><span>{end}</span>")
    if deadline:
        out += box.format(label, f"<span>{deadline}</span><span>⏳ 4 gün kaldı!</span>")
    return out


class Anbean(unittest.TestCase):
    def setUp(self):
        # year inference depends on today; pin it to the week the bug was seen
        for mod in ("scraper.common", "scraper.sources", "scraper.run"):
            p = patch(f"{mod}.TODAY", date(2026, 12, 21))
            p.start()
            self.addCleanup(p.stop)

    def scrape(self, card_html, page):
        get = patch.object(sources, "get", side_effect=page if isinstance(page, Exception) else None,
                           return_value=SimpleNamespace(text=page))
        with get as self.get:
            return sources._anbean_cards(BeautifulSoup(card_html, "html.parser"), None, set())

    def test_yearless_card_date_rolls_forward(self):
        """The root cause: an October 2025 deadline reads as October 2027."""
        self.assertEqual(common.parse_tr_date("12 Ekim"), date(2027, 10, 12))

    def test_closed_detail_page_is_skipped(self):
        self.assertEqual(self.scrape(card(), detail(body=CLOSED_TEXT)), [])

    def test_completed_card_is_skipped_without_a_request(self):
        self.assertEqual(self.scrape(card(button="Tamamlandı", passive=True), detail()), [])
        self.get.assert_not_called()

    def test_open_event_is_kept_with_detail_page_dates(self):
        [e] = self.scrape(
            card("25 Ocak", "05 Şubat", "27 Aralık"),
            # the body mentions other dates, which must not win over the info box
            detail("25 Ocak 2027 19:00", "05 Şubat 2027 21:00", "27 Aralık 2026 23:59",
                   body="7 Şubat Son Başvuru Tarihi 17 Nisan Son Başvuru"),
        )
        self.assertEqual((e.start, e.end, e.deadline), ("2027-01-25", "2027-02-05", "2026-12-27"))
        self.assertTrue(is_active(e))

    def test_registration_label_variant(self):
        [e] = self.scrape(card(), detail("03 Şubat 2027 11:00", "04 Şubat 2027 16:00",
                                         "04 Şubat 2027 16:00", label="Son Kayıt Tarihi"))
        self.assertEqual(e.deadline, "2027-02-04")

    def test_past_year_on_detail_page_is_not_active(self):
        [e] = self.scrape(card(), detail("21 Ekim 2025 09:00", "06 Aralık 2025 17:00", "12 Ekim 2025 23:59"))
        self.assertEqual(e.deadline, "2025-10-12")
        self.assertFalse(is_active(e))

    def test_deadline_after_end_is_not_accepted(self):
        """Detail page unreachable: the card alone gives deadline 2027-10-12, end 2026-12-06."""
        [e] = self.scrape(card(), OSError("down"))
        self.assertEqual((e.end, e.deadline), ("2026-12-06", "2026-12-06"))
        self.assertFalse(is_active(e))


if __name__ == "__main__":
    unittest.main()
