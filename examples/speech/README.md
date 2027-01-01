# Measure word error rate

Run `./bin/tachyon run examples/speech --production -- examples/speech/pairs.tsv` from the checkout. The sample prints `20.0`. Replacing “lights” with “light” costs one edit across five reference words.

Each UTF-8 line contains a reference, one tab and the recognised text. There is no header. Repeated spaces are ignored. Spelling, case and punctuation count. Prepare word boundaries and normalisation before scoring. A blank reference still counts any words inserted during silence.

The evaluator adds up the minimum insertions, deletions and substitutions for each pair. It divides the total by the number of reference words and multiplies by 100. The result can exceed 100. A corpus with no reference words has no defined rate.

The reader handles one line at a time. Each side can contain up to 1,024 tokens, subject to the file reader's line limit. The comparison uses one row of integers sized to the shorter side. Import `distance` from the [metrics module](src/metrics.ty) to compare token lists directly.

## Decode word scores

Run `./bin/tachyon run examples/speech --production -- --ctc scores.tsv` to score a model that emits one score per word per frame. Use UTF-8 text with tabs between columns. The first label is `<blank>`. Each utterance starts with `>` followed by its reference words and ends with a period on its own line.

```text
<blank>	go	now
>go go now
-128	0	0
1	127	0
-1	-1	-1
1	3	0
0	0	1
.
>go
0	0	5
.
```

This prints `25.0`. The decoder picks the first highest score. The first two frames both pick “go” and collapse into one word. A blank separates that word from the next “go”. The first line of speech becomes “go go now”. The second produces “now” instead of “go”. That is one error in four reference words.

Use integer scores from −128 to 127 with a common scale and zero point across each frame. Each label must be a distinct word. The header accepts up to 255 words plus the blank in 8 KiB. The evaluator reads one frame at a time, up to 65,536 per utterance. Each utterance needs at least one frame and a terminator. A truncated utterance stops the evaluation before a percentage is printed.

This is greedy connectionist temporal classification (CTC) decoding for whole words. Supply scores from an external model. It does not load a model, decode subwords or process raw audio.
