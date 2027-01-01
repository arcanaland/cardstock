---
title: Submit
---

To request a tarot deck be added to this database, please gather pertinent information such as its name and a link to a video flip through and either:

1. Create an issue on [GitHub](https://github.com/arcanaland/tuckbox/issues/new/choose) (preferred); or
2. Send me an email at [contact@arcana.land](mailto:contact@arcana.land).

## Decks with Color Palettes

The color palettes in the database are made from tarot decks that I personally own. If you are a tarot deck creator and would like to send me a copy of your deck to list, please send an email to [contact@arcana.land](mailto:contact@arcana.land).

Otherwise, if you have images of a tarot deck and are comfortable with Git and command-line tools, please refer to the following section.

### Manual Submission

The most straightforward way to create a tarot deck in Arcana Land's [Tarot Deck Format](https://github.com/arcanaland/specifications/releases/download/deck%2Fv2.0-rc.2/deck-v2.0-rc.2.pdf) is to create a deck in the free desktop application [Tarot Canvas](https://docs.arcana.land/tarot-canvas/) for Mac and Linux (Windows coming soon!). Once created in the app, you can export it to a `.tarotdeck` file that can be used in the next step.

The actual database is a Git repository that is hosted on GitHub at [arcanaland/tuckbox](https://github.com/arcanaland/tuckbox). To add your `.tarotdeck` to the database, clone the repository and follow the instructions in its README to submit a pull request. 

Note that the `tuckbox` tool will strip the artwork from the submission and generate color palettes. The database itself does not contain any artwork.


 
