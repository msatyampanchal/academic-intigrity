# Reworded passages

`passages.json` holds 16 passages from open-access papers and a rewrite of each.

- **The rewrites were written by an AI model for this test.** They are not from any author's work and say nothing about the papers they are based on.
- Originals: CC BY articles in PubMed Central. Each entry gives the article's PMC number, DOI and licence. Citation: open the DOI. Changes: sentences were extracted, and rewritten in `paraphrase`.
- Date: December 2026. Not split: all 16 are used once, in `backend/scripts/evaluate_paraphrase.py`.
- Known gaps: biomedical English only, one writer, two or three sentences each. The rules were adjusted after a first look at these passages, so the result is favourable.
