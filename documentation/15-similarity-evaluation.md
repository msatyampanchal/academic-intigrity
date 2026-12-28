# 15. Similarity evaluation

Engines `overlap` 1.0.0 and `paraphrase` 1.0.0, measured in December 2026 on openly licensed papers from PubMed Central. Raw results: [similarity](evaluations/similarity-1.0.0.json), [paraphrase](evaluations/paraphrase-1.0.0.json), [extraction](evaluations/extraction-1.0.0.json), [scans](evaluations/ocr.json).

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

## Finding reworded passages

An AI model rewrote 16 passages of two or three sentences from open-access papers in its own words ([the texts](../datasets/paraphrase/README.md)). Each was planted in an unrelated paper.

| Result | Passages |
|---|---|
| Original passage found | 13 of 16 |
| Only another part of the right paper found | 2 of 16 |
| Missed | 1 of 16 |
| Found by matching wording | 0 of 16 |

**This is a small, favourable test.** The same 16 passages were tried once while the rules were being chosen, and they were written by one AI model, not by people.

Single reworded sentences are found far less often. In [ParaSCI](https://github.com/dqxiu/ParaSCI), whose sentence pairs were collected automatically and are not all true paraphrases, 18% (arXiv) and 37% (ACL) of the pairs that wording misses were close enough to be reported alone.

**False alarms:** in 80 unrelated papers, not used to choose the rules, 0.8% of sentences were flagged. Half the papers had none and nine in ten had three or fewer. Most were routine statements about statistics, sequencing or genome structure, and author contributions. Mitochondrial genome reports, which all follow one pattern, produced many.

On 12 papers, the database index gave the same findings as comparing with every stored sentence.

## Reading PDFs

Compared with the publisher's own XML for 56 papers: no failures, half of the papers kept at least 98.5% of the words, and nine in ten kept at least 95.6%. The reference list was found in 54 of 56. Without it, references count as ordinary text and the result says so.

## Reading scans

The first pages of six papers were turned into pictures, spoiled in three ways, and read back with Tesseract 5.3.

| Scan | Copied words still matched, median | Lowest | Five-word sequences read correctly, median |
|---|---|---|---|
| Clean, 300 dpi | 93% | 77% | 90% |
| Office scanner, 200 dpi, slightly tilted and blurred | 94% | 85% | 88% |
| Poor, 120 dpi, tilted, noisy | 75% | 67% | 44% |

"Still matched" compares the scan with its own original, as if everything had been copied. Without scanning it is 100%.

- **A figure from a scan is likely to be too low.** The result says so, and marks poor scans. Five of the six poor scans were marked, and none of the others.
- The worst clean result was a two-column page where some lines were read straight across both columns.
- Six real journal issues from the 1860s were read with 93 to 95% confidence, except one page at 75%. No correct text exists to compare them with.
- 104 pages took 70 seconds with four processors.

## Limits of this evidence

- Only six papers were used for scans, and the spoiling was simulated. Photographs of pages, handwriting and other languages were not measured.

- Edits were random word changes. People edit differently.
- The paraphrase test used 92 papers as the library. A larger library gives more chances for a false alarm, and also makes routine sentences easier to recognise. The net effect has not been measured.
- Translated text was not tested.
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

```bash
uv run python scripts/evaluate_paraphrase.py --json ../documentation/evaluations/paraphrase-1.0.0.json
```

Add `--parasci FOLDER` with a copy of ParaSCI for the single-sentence figures. It states no licence, so it is not included here.

```bash
uv run python scripts/evaluate_ocr.py --articles 6 --pages 3 --json ../documentation/evaluations/ocr.json
```

Run these after any change to an engine, and raise its version if results change.
