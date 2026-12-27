---
title: Submit
---

> **Note**: The current process to submit a tarot deck to the database is fairly involved and technical. We hope in the future to improve this process to allow for easier submission.

The easiest way to create a tarot deck in Arcana Land's [Tarot Deck Format](https://github.com/arcanaland/specifications/releases/download/deck%2Fv2.0-rc.2/deck-v2.0-rc.2.pdf) is to manually create a deck in the free desktop application [Tarot Canvas](https://docs.arcana.land/tarot-canvas/) for Mac and Linux (Windows coming soon!). Once created in the app, you can export it to a `.tarotdeck` file that can be used in the next step.

The actual database is a git repository that is currently hosted on GitHub at [arcanaland/tuckbox](https://github.com/arcanaland/tuckbox). To add your `.tarotdeck` to the database, clone the repository and follow the instructions in its README to submit a pull request. 

Note that the `tuckbox` tool will strip the artwork from the submission and generate color palettes. The database itself does not contain any artwork.


 
