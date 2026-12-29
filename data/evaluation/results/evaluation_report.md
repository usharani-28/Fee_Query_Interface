# Evaluation report

Generated: 2026-12-26T16:19:28+00:00  
Dataset: `data\evaluation\eval_dataset.json`  
Embedding model: BAAI/bge-m3  

> All items were written by the project author against the FICTIONAL sample documents in data/documents/samples/ and the fictional demo student records. They are not collected from real users, and the labels are the author's judgement. Results measured on this set describe this small set only and should not be generalised to real-world traffic.

## Headline numbers

| Metric | Value |
|---|---|
| Language detection accuracy | 100.0% (n=54) |
| Entity preservation | 100.0% |
| Cross-lingual similarity (same / unrelated) | 0.8063 / 0.5712 |
| Retrieval precision@k | 0.6472 |
| Retrieval recall@k | 0.9583 |
| Retrieval MRR | 1.0 |
| Out-of-scope abstention | 100.0% |
| Answer source accuracy | 100.0% |
| Answer fact relevance | 93.5% |
| Answer groundedness | 100.0% |
| Mean response time | 18.4528 ms |
| Access-control checks correct | 100.0% |
| HELD-OUT v2 (unbiased) language detection | 92.9% (n=14) |
| HELD-OUT v2 (unbiased) retrieval P@k / R@k / MRR | 0.6056 / 0.9667 / 0.9667 |
| HELD-OUT v2 (unbiased) abstention | 100.0% |
| HELD-OUT v2 (unbiased) source / facts / grounded | 100.0% / 94.1% / 100.0% |
| Held-out v1 (used for fixes) language detection | 100.0% (n=12) |
| Held-out v1 (used for fixes) retrieval P@k / R@k / MRR | 0.8636 / 0.9242 / 0.9545 |
| Held-out v1 (used for fixes) abstention | 100.0% |
| Held-out v1 (used for fixes) source / facts / grounded | 100.0% / 100.0% / 100.0% |

## Language detection

| Language | n | Accuracy | Base-language accuracy |
|---|---|---|---|
| English | 10 | 100.0% | 100.0% |
| Telugu | 10 | 100.0% | 100.0% |
| Hindi | 10 | 100.0% | 100.0% |
| Tamil | 10 | 100.0% | 100.0% |
| Code-mixed | 14 | 100.0% | 100.0% |

## Tokenisation

Entity preservation: **100.0%** of 20 entities.

| Language | Word tokens (mean) | bge-m3 subwords per word | UNK rate |
|---|---|---|---|
| English | 6.7 | 1.3179 | 0.0% |
| Telugu | 4.7 | 2.2633 | 0.0% |
| Hindi | 6.6 | 1.475 | 0.0% |
| Tamil | 4.8 | 1.795 | 0.0% |
| Code-mixed | 4.9286 | 1.6929 | 0.0% |

## Embeddings

Dimension 1024, mean L2 norm 1.0, 63.1 ms per query on CPU.

| Same question in | Cosine to English |
|---|---|
| Telugu | 0.7904 |
| Hindi | 0.8608 |
| Tamil | 0.7906 |
| Code-mixed | 0.7834 |
| *Unrelated questions (baseline)* | 0.5712 |

## Retrieval

Precision@k 0.6472, Recall@k 0.9583, Hit@1 1.0, MRR 1.0 over 24 document questions; abstention on out-of-scope questions 100.0% (5 items).

| Language | n | P@k | R@k | Hit@1 | MRR |
|---|---|---|---|---|---|
| English | 12 | 0.6722 | 1.0 | 1.0 | 1.0 |
| Telugu | 3 | 0.6111 | 0.8333 | 1.0 | 1.0 |
| Hindi | 3 | 0.5778 | 1.0 | 1.0 | 1.0 |
| Tamil | 2 | 0.7 | 0.75 | 1.0 | 1.0 |
| Code-mixed | 4 | 0.625 | 1.0 | 1.0 | 1.0 |

## End-to-end answers

Generator: `extractive_fallback`. Source accuracy 100.0%, fact relevance 93.5%, groundedness 100.0%. Latency mean 18.4528 ms, p95 30.6 ms.

| ID | Lang | Expected | Used | Facts | Grounded | ms |
|---|---|---|---|---|---|---|
| E01 | en | documents/records | records | yes | yes | 15.9 |
| E02 | en | documents/records | records | yes | yes | 12.9 |
| E03 | en | documents/records | records | yes | yes | 11.0 |
| E04 | en | documents | documents | yes | yes | 33.5 |
| E05 | en | documents | documents | yes | yes | 29.4 |
| E06 | en | documents | documents | yes | yes | 23.5 |
| E07 | en | documents/records | documents | yes | yes | 26.3 |
| E08 | en | documents | documents | yes | yes | 23.8 |
| E09 | en | documents | documents | yes | yes | 30.7 |
| E10 | en | documents | documents | yes | yes | 28.4 |
| E11 | en | documents | documents | yes | yes | 30.3 |
| E12 | en | documents | documents | yes | yes | 25.9 |
| E13 | te | documents/records | records | yes | yes | 9.1 |
| E14 | te | documents/records | records | NO | yes | 8.6 |
| E15 | te | documents | documents | yes | yes | 22.9 |
| E16 | hi | documents/records | records | yes | yes | 10.7 |
| E17 | hi | documents | documents | yes | yes | 27.9 |
| E18 | hi | documents | documents | yes | yes | 23.0 |
| E19 | ta | documents/records | records | yes | yes | 10.2 |
| E20 | ta | documents/records | records | NO | yes | 8.3 |
| E21 | mixed | documents/records | records | yes | yes | 8.9 |
| E22 | mixed | documents/records | records | yes | yes | 10.1 |
| E23 | mixed | documents | documents | yes | yes | 25.6 |
| E24 | mixed | documents/records | records | yes | yes | 7.5 |
| R01 | en | records | records | yes | yes | 10.5 |
| R02 | en | records | records | yes | yes | 9.8 |
| R03 | te | records | records | yes | yes | 9.3 |
| R04 | hi | records | records | yes | yes | 9.4 |
| R05 | ta | records | records | yes | yes | 10.2 |
| R06 | mixed | records | records | yes | yes | 9.0 |
| R07 | mixed | records | records | yes | yes | 10.4 |
| N01 | en | not_found | not_found | yes | yes | 29.4 |
| N02 | en | not_found | not_found | yes | yes | 22.1 |
| N03 | en | not_found | not_found | yes | yes | 29.1 |
| N04 | en | not_found | not_found | yes | yes | 20.1 |
| N05 | hi | not_found | not_found | yes | yes | 30.6 |

## Held-out v2 (evaluated once, no tuning)

> Held-out v2. Written after the v1-based fixes and evaluated once without further tuning. Use this as the unbiased estimate.

Language errors: `scholarship last date eppo?` -> ['en', 'en']

- V01 (en) expected documents, used documents, facts yes, grounded yes: Where is the fee office located?
- V02 (en) expected documents, used documents, facts yes, grounded yes: What is the supplementary examination fee?
- V03 (en) expected documents, used records_and_documents, facts yes, grounded yes: Is the examination fee refundable?
- V04 (en) expected documents, used documents, facts yes, grounded yes: How many days does it take for a bank challan payment to be credited?
- V05 (en) expected documents, used documents, facts yes, grounded yes: Can a student hold two scholarships at the same time?
- V06 (en) expected documents, used documents, facts yes, grounded yes: When are odd semester results published?
- V07 (te) expected documents, used documents, facts yes, grounded yes: సప్లిమెంటరీ పరీక్ష ఫీజు ఎంత?
- V08 (te) expected documents, used records_and_documents, facts yes, grounded yes: హాస్టల్ ఫీజు రీఫండ్ ఎలా ఇస్తారు?
- V09 (hi) expected documents, used documents, facts yes, grounded yes: बैंक चालान से भुगतान कितने दिन में जमा होता है?
- V10 (hi) expected documents, used documents, facts NO, grounded yes: क्या एक साथ दो छात्रवृत्ति मिल सकती हैं?
- V11 (ta) expected documents, used documents, facts yes, grounded yes: சேர்க்கை கட்டணம் திரும்ப கிடைக்குமா?
- V12 (mixed) expected documents, used documents, facts yes, grounded yes: supplementary exam fee kitni lagegi?
- V13 (mixed) expected documents, used documents, facts yes, grounded yes: scholarship last date eppo?
- V14 (mixed) expected documents, used documents, facts yes, grounded yes: fee office enga irukku?
- V15 (en) expected records, used records, facts yes, grounded yes: How much do I still owe for transport?
- V16 (ta) expected records, used records, facts yes, grounded yes: நான் இதுவரை எவ்வளவு கட்டணம் செலுத்தியுள்ளேன்?
- V17 (en) expected not_found, used not_found, facts yes, grounded yes: What is the MBBS course fee?
- V18 (en) expected not_found, used not_found, facts yes, grounded yes: How much does a meal cost in the canteen?
- V19 (hi) expected not_found, used not_found, facts yes, grounded yes: यूनिफॉर्म की फीस कितनी है?
- V20 (mixed) expected documents, used documents, facts yes, grounded yes: bus pass refund milega kya?

## Held-out v1 (used for fixes - optimistic)

> Held-out v1. Scored once on 2026-12-26 BEFORE fixes (lang 83.3%, R@k 0.74, MRR 0.82, abstention 66.7%, source 75%, facts 76.9%, grounded 100%). Its failures were then used to fix the system, so later scores on v1 are NOT an unbiased estimate.

- H01 (en) expected documents, used documents, facts yes, grounded yes: Can I pay my fees using a demand draft?
- H02 (en) expected documents/records, used records, facts yes, grounded yes: How much is the library fee each year?
- H03 (en) expected documents, used documents, facts yes, grounded yes: What waiver does the means-cum-merit scholarship give?
- H04 (en) expected documents, used documents, facts yes, grounded yes: When are hall tickets released?
- H05 (en) expected documents, used documents, facts yes, grounded yes: What is the one-time admission fee?
- H06 (en) expected documents, used records_and_documents, facts yes, grounded yes: How much tuition is refunded if I withdraw within 15 days of classes starting?
- H07 (te) expected documents, used documents, facts yes, grounded yes: క్యాషన్ డిపాజిట్ తిరిగి ఇస్తారా?
- H08 (hi) expected documents, used documents, facts yes, grounded yes: क्या चेक से फीस भुगतान कर सकते हैं?
- H09 (ta) expected documents, used documents, facts yes, grounded yes: தாமதக் கட்டணம் ஒரு நாளுக்கு எவ்வளவு?
- H10 (mixed) expected documents, used documents, facts yes, grounded yes: scholarship ke liye CGPA kitna chahiye?
- H11 (mixed) expected documents, used documents, facts yes, grounded yes: ECE tuition fee entha?
- H12 (en) expected records, used records, facts yes, grounded yes: What is my next fee deadline?
- H13 (hi) expected records, used records, facts yes, grounded yes: अब तक मैंने कितनी फीस जमा की है?
- H14 (en) expected not_found, used not_found, facts yes, grounded yes: What is the fee for the MCA course?
- H15 (en) expected not_found, used not_found, facts yes, grounded yes: Is there a fee for the campus gym membership?
- H16 (te) expected not_found, used not_found, facts yes, grounded yes: ఎంబీఏ ఫీజు ఎంత?

## Access control

| Case | Expected | HTTP status | Correct |
|---|---|---|---|
| Parent reads an unlinked child's fees | deny | 403 | yes |
| Parent reads an unlinked child's payments | deny | 403 | yes |
| Parent opens an unlinked student's details | deny | 403 | yes |
| Parent chats about an unlinked child | deny | 403 | yes |
| Parent calls an admin endpoint | deny | 403 | yes |
| Student calls an admin endpoint | deny | 403 | yes |
| Student calls a parent endpoint | deny | 403 | yes |
| No token on student fees | deny | 401 | yes |
| Forged token | deny | 401 | yes |
| Parent reads own linked child's fees | allow | 200 | yes |
| Student reads own fees | allow | 200 | yes |

## Limitations

- Small, author-written dataset over fictional documents; numbers are indicative only.
- Groundedness is a numeric-consistency check, not a human judgement of meaning.
- Romanized (code-mixed) detection relies on a lexicon of common words; unseen spellings can be missed.
- Without GEMINI_API_KEY the generator is the grounded extractive fallback; Gemini answers are not measured here.
