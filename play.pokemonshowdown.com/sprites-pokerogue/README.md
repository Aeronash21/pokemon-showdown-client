# PokéRogue's sprites

This client shows [PokéRogue](https://pokerogue.net)'s pictures instead of Showdown's, in every format: battle sprites, Pokémon icons and item icons. Pokémon and items PokéRogue doesn't draw keep Showdown's.

- `<tier>/<id>.webp`, `<tier>-back/<id>.webp`: battle sprites, animated as in PokéRogue (its "Experimental" sprite set: its experimental animations where it has them), named by Showdown species ID (`-f` = female). Tiers: `normal`, `shiny`, and PokéRogue's shiny variants `rare` and `epic`.
- `icons.png`: Pokémon icons; `items.png`: item icons (PokéRogue's, centred on Showdown's 24×24).
- `pokerogue-sprites.js`: which exist, their sizes and places in the sheets.

Made by `build-tools/build-pokerogue-sprites` from PokéRogue's assets ([pokerogue-assets](https://github.com/pagefaultgames/pokerogue-assets), commit `9dcb89dcb4a3f1988abf89f5d0e808942c663b97`); don't edit by hand. All rights to the images stay with PokéRogue and its artists ([credits](https://github.com/pagefaultgames/pokerogue/blob/beta/CREDITS.md)).
