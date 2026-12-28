# 15. Similarity evaluation

Engine `overlap` 1.0.0, measured in December 2026 on openly licensed papers from PubMed Central. Raw results: [similarity](evaluations/similarity-1.0.0.json), [extraction](evaluations/extraction-1.0.0.json).

## Finding copied passages

Passages from 200 source papers were planted in 40 other papers. "Edited" is the share of words changed at random by a program.

| Passage | Unedited | 10% edited | 20% edited | 30% edited |
|---|---|---|---|---|
| 15 words | 40 of 40 | 33 of 40 | 21 of 40 | 11 of 40 |
| 40 words | 38 of 38 | 39 of 39 | 32 of 39 | 30 of 40 |
| 100 words | 40 of 40 | 39 of 39 | 39 of 39 | 28 of 40 |

**Unedited copying was always found. Short or heavily edited passages are often missed.**

## Wording shared by unrelated papers

Without anything planted, 1.13% of a paper's words matched the library on average, in 4.7 matches. Most are standard phrases such as "was approved by the Ethics Committee of the". A figure of a few percent is therefore normal, and a larger library will raise it.

## Reading PDFs

Compared with the publisher's own XML for 56 papers: no failures, half of the papers kept at least 98.5% of the words, and nine in ten kept at least 95.6%. The reference list was found in 54 of 56. Without it, references count as ordinary text and the result says so.

## Limits of this evidence

- Edits were random word changes. People paraphrase differently, and paraphrase is not covered.
- All papers are biomedical and in English.
- Nobody has labelled real cases by hand, so there is no precision figure.
- Accuracy for DOCX, ODT, RTF and LaTeX has not been measured.
- Papers with unusual headings may be put in one unlabelled section.
- The matching test used 200 sources, so the 300-candidate limit was never reached. In a trial with 1,939 sources it was reached by three of six papers, all longer than 10,000 words.

## Repeat it

In `backend/`:

```bash
uv run python scripts/evaluate_similarity.py --json ../documentation/evaluations/similarity-1.0.0.json
```

```bash
uv run python scripts/evaluate_extraction.py --json ../documentation/evaluations/extraction-1.0.0.json
```

Run both after any change to an engine, and raise its version if results change.
