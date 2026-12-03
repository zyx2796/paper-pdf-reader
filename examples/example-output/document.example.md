<!-- EXAMPLE OUTPUT - illustrative only, not an official case result. -->

---
source: attention.pdf
sha256: bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697
pages: 15
engine: pdflens 1.0 (PyMuPDF text layer, layout reconstruction)
generated: 2026-12-03T01:23:51+08:00
---

# Attention Is All You Need

**Authors (as printed):** Ashish Vaswani; Noam Shazeer; Niki Parmar; Jakob Uszkoreit

**Affiliations:** Google Brain Google Brain Google Research Google Research; Google Research University of Toronto Google Brain; Google Brain Google Brain Google Research Google Research avaswani@google.com; noam@google.com nikip@google.com usz@google.com

**Contact:** avaswani@google.com, noam@google.com, nikip@google.com, usz@google.com, llion@google.com, aidan@cs.toronto.edu

> **Abstract** `[p1]`
>
> The dominant sequence transduction models are based on complex recurrent or convolutional neural
> networks that include an encoder and a decoder. The best performing models also connect the
> encoder and decoder through an attention mechanism. We propose a new simple network
> architecture, the Transformer, based solely on attention mechanisms, dispensing with recurrence
> and convolutions entirely. Experiments on two machine translation tasks show these models to be
> superior in quality while being more parallelizable and requiring significantly less time to
> train. Our model achieves 28.4 BLEU on the WMT 2014 English-to-German translation task,
> improving over the existing best results, including ensembles, by over 2 BLEU. On the WMT 2014
> English-to-French translation task, our model establishes a new single-model state-of-the-art
> BLEU score of 41.8 after training for 3.5 days on eight GPUs, a small fraction of the training
> costs of the best models from the literature. We show that the Transformer generalizes well to
> other tasks by applying it successfully to English constituency parsing both with large and
> limited training data.

## Structure recovered

- pages parsed: **15**
- headings: **11** (numbered: 8, levels: [1, 2])
- tables: **4** · figures: **6** · display formulas: **6** (numbered 2)
- references: **40** · captions linked to floats: **7**
- reading-order warnings: **0** · unreadable glyphs: **0**

### Table of contents (reconstructed)

- Abstract `[p1]`
- 1 Introduction `[p2]`
- 2 Background `[p2]`
- 3 Model Architecture `[p2]`
  - 3.1 Encoder and Decoder Stacks `[p3]`
- 4 Why Self-Attention `[p6]`
- 5 Training `[p7]`
- 6 Results `[p8]`
- 7 Conclusion `[p10]`
- References `[p10]`
- Input-Input Layer5 `[p13]`


<!-- page 1 -->

<a id="p1-b01"></a>
`[1]` Provided proper attribution is provided, Google hereby grants permission to reproduce the tables and figures in this paper solely for use in journalistic or

<a id="p1-b03"></a>
`[1]` scholarly works.

<a id="p1-b04"></a>
`[1]` Attention Is All You Need

<a id="p1-b05"></a>
`[1]` Ashish Vaswani∗ Noam Shazeer∗ Niki Parmar∗ Jakob Uszkoreit∗

<a id="p1-b06"></a>

... (truncated) ...

## Table excerpt (from tables/table-01.md)

<!-- tbl-6-1 page 6 bbox [118.6, 113.2, 493.4, 186.9] grid 6x5 -->

| Layer Type | Complexity per Layer | Sequential | Maximum Path Length |  |
| --- | --- | --- | --- | --- |
|  |  | Operations |  |  |
| Self-Attention | O(n2 d) · | O(1) | O(1) |  |
| Recurrent | d2) O(n · | O(n) | O(n) |  |
| Convolutional | d2) O(k n · · | O(1) | O(logk(n)) |  |
| Self-Attention (restricted) | O(r n d) · · | O(1) | O(n/r) |  |
