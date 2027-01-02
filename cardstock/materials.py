"""What every page is made from, and where each deck and card is."""

from dataclasses import dataclass

from markupsafe import Markup

from cardstock.arcana import CANONICAL_CARDS, Card, Deck, seat
from cardstock.art import Join
from cardstock.channels import Channels
from cardstock.commentary import Commentaries
from cardstock.content import Content
from cardstock.curated import Curated
from cardstock.formats import numeral
from cardstock.inputs import Export
from cardstock.urls import card_url


@dataclass(frozen=True)
class CardPages:
    """What the card pages need. A site without the commentaries has none."""

    deck: Deck  # the one they show
    commentaries: Commentaries


@dataclass(frozen=True)
class Materials:
    export: Export
    joined: Join
    copy: Content
    curated: Curated
    rws: Deck | None  # has the usual names, even in a site with no card pages
    card_pages: CardPages | None
    channels: Channels

    def deck_url(self, deck: Deck) -> str:
        """A deck's page: /<name>/, or its permanent path when the export has no names."""
        names = self.export.names
        return f"/id/{deck.uuid}/" if names is None else f"/{names.decks[deck.uuid]}/"

    def deck_ids(self, deck: Deck) -> list[str]:
        """A deck's UUID, then any others that lead to it."""
        names = self.export.names
        return [deck.uuid] if names is None else names.ids(deck.uuid)

    def deck_names(self, deck: Deck) -> list[str]:
        """Every name in a path that leads to a deck."""
        names = self.export.names
        return [] if names is None else names.ever(deck.uuid)

    def card_urls(self, deck: Deck) -> dict[str, str]:
        """The page of each of a deck's cards that has one."""
        if self.card_pages is None:
            return {}
        shown = self.card_pages.deck
        keys = (c.key for c in deck.cards if c.key in CANONICAL_CARDS)
        seats = ((key, seat(key, deck.pattern, shown.pattern)) for key in keys)
        return {key: card_url(at) for key, at in seats if at is not None}

    def _pattern(self, identifier: str | None) -> str:
        key = f"pattern.{identifier}"
        return self.copy.label(key) if self.copy.has(key) else identifier or ""

    def reseated(self, card: Card, rws: Deck, other: Card, deck: Deck) -> Markup:
        """Why a card's number in a deck isn't its number in the deck the pages show."""
        return self.copy.string("reseated").format(
            card=card.name,
            source_number=numeral(card.number),
            source_pattern=self._pattern(rws.pattern),
            deck_number=numeral(other.number),
            deck_pattern=self._pattern(deck.pattern),
        )
