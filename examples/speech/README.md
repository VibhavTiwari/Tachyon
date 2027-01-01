# Measure word error rate

Run `./bin/tachyon run examples/speech --production -- examples/speech/pairs.tsv` from the checkout. The sample prints `20.0`. Replacing “lights” with “light” costs one edit across five reference words.

Each UTF-8 line contains a reference, one tab and the recognised text. There is no header. Repeated spaces are ignored. Spelling, case and punctuation count. Prepare word boundaries and normalisation before scoring. A blank reference still counts any words inserted during silence.

The evaluator adds up the minimum insertions, deletions and substitutions for each pair. It divides the total by the number of reference words and multiplies by 100. The result can exceed 100. A corpus with no reference words has no defined rate.

The reader handles one line at a time. Each side can contain up to 1,024 tokens, subject to the file reader's line limit. The comparison uses one row of integers sized to the shorter side. Import `distance` from the [metrics module](src/metrics.ty) to compare token lists directly.
