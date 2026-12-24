# 0012. The draft guide is a knowledge source

- **Date:** 24 December 2026
- **Status:** accepted
- **Code:** `tools/draft_pack_builder.py`, `core/draft/`, `packs/draft/7.42a/`
- **Roadmap:** v3.1 section 6.1, Appendix B item 4

## Decision

1. `dota2_hero_draft_guide_7.42a.md` is parsed by `tools/draft_pack_builder.py` into `packs/draft/7.42a/draft.json`. Code never reads the Markdown at runtime.
2. The pack records the source file, its SHA-256 hash, the patch and the date.
3. Named heroes resolve to patch-pack keys through an explicit alias map. An unresolved name fails the build.
4. Composition tags are proposed by a keyword pass into `profiles.yaml`. The player reviews and commits them; free text is never turned into facts silently.
5. A hero listed as both good and bad against the same enemy is a **mixed** matchup, as the player intends. It stays mixed: the blueprint cites it neither as a target nor as a threat. Good with X as an ally and bad against X as an enemy is allowed and only listed.
6. All draft-pack knowledge is **assumed**, with source `draft_guide@7.42a`. It shapes plans and confidence and never triggers an urgent message alone.
7. The coach never fetches from the sites the guide links to.
8. Draft-time pick suggestions stay Amber.
