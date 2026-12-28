# 12. External services and licences

**No manuscript text is sent to any outside service.** The similarity library is copied from PubMed Central and searched locally.

## Scholarly data

| Service | Use | Access and limits | Commercial use |
|---|---|---|---|
| Crossref | DOI, metadata, retractions (includes Retraction Watch data) | Free. With a contact address: 10 requests a second for DOI lookups, 3 for searches. [Limits](https://crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/), [changes](https://community.crossref.org/t/refining-rest-api-limits-for-improved-stability-and-reliability/16137) | Suitable |
| OpenAlex | Finding candidate sources | Key required; about $1 of free use a day, then prepaid. [Pricing](https://help.openalex.org/access/pricing/), [keys](https://developers.openalex.org/guides/authentication) | Suitable; measure cost |
| Semantic Scholar | Metadata, related papers | 1 request a second per key | **Not allowed under the [standard licence](https://api.semanticscholar.org/license).** Needs an agreement with Ai2, so it is not planned |
| PubMed Central Open Access Subset | **In use:** full text for the similarity library | Bulk retrieval only through [approved services](https://pmc.ncbi.nlm.nih.gov/tools/openftlist/), including the [AWS copy](https://registry.opendata.aws/ncbi-pmc/) used here | Depends on each article's licence. We store only CC0 and CC BY, and record the licence |
| PubMed, Europe PMC, Unpaywall, OpenCitations | Metadata and open full text | Terms not checked yet | Check before use |

Rules for sources:

- Store each source's licence and retrieval date. Free to read is not the same as free to copy into an index.
- Do not claim coverage of a database we have no licence for.
- Searching sends short phrases from a manuscript to someone else. That counts as external processing and needs consent. Prefer an index we host.

## AI detection vendors

Public prices in December 2026. None has been evaluated or chosen. Each must pass the [release gate](13-detection-evaluation.md).

| Vendor | Public price |
|---|---|
| Pangram | [$0.05 per 1,000 words](https://pangram.com/pricing); a [third-party article](https://www.eesel.ai/blog/pangram-4-pricing) reports a large increase |
| Sapling | [$5 per million characters](https://sapling.ai/docs/api/pricing/) |
| Copyleaks | [One credit per 250 words](https://copyleaks.com/pricing) |

Before using a vendor, get in writing: no training on our text, deletion after processing, processing location, breach notice, a fixed model version and notice before it changes.

## Software licences that matter

| Component | Point |
|---|---|
| PyMuPDF, named in the brief | Offered under AGPL or a commercial licence. In a closed-source hosted service it needs the commercial one. Phase 1 uses **pypdfium2** instead, under permissive licences |
| Model weights | The licence of the weights and of the training data both apply. Many research models forbid commercial use |
| all-MiniLM-L6-v2, **in use** for paraphrase detection | [Apache 2.0](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). Runs on our servers, using a copy [published by the Chroma project](https://github.com/chroma-core/chroma) and pinned by checksum. It was trained on many public datasets, and we have not reviewed their individual terms: include this in the legal review before launch |
| ONNX Runtime, **in use** to run that model | MIT. **Its official packages report usage to Microsoft by default** ([privacy note](https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md)). We switch this off in code and in the image, and a test checks it. Check again when upgrading |
| Tesseract, **in use** for scanned pages | [Apache 2.0](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE). Runs on our servers |
| GROBID, Apache Tika, spaCy | Understood to be permissively licensed; confirm the exact version and model when adopting |

Run a licence scan in CI before launch.
