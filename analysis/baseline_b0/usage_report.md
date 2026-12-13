# Token usage and cost

- run id: `b0-full-muse-01`
- requests in the run: 500
- providers: openai_compatible, scaledown
- models: classify-1, muse-ember-1.1, toolcall

## Per model

| Provider | Model | Calls | Input tokens | Cached input | Output tokens | Reasoning | Image | Total tokens | Est. cost (USD) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| openai_compatible | muse-ember-1.1 | 2,914 | 42,090,288 | 38,355,956 | 2,618,435 | 1,167,631 | 0 | 44,708,723 | 2.0662 |
| scaledown | classify-1 | 2,084 | 2,175,696 | 0 | 6,252 | 0 | 0 | 2,181,948 | 0.1088 |
| scaledown | toolcall | 521 | 3,115,580 | 0 | 66,688 | 0 | 0 | 3,182,268 | 0.1558 |
| **all** | | 5,519 | 47,381,564 | 38,355,956 | 2,691,375 | 1,167,631 | 0 | 50,072,939 | 2.3307 |

## Totals and averages

- total tokens (input + output): 50,072,939
- estimated total cost: $2.3307
- average tokens per request: 100,146 (input 94,763, output 5,383)
- average model calls per request: 11.04
- estimated cost per request: $0.0047

Reasoning and cached tokens are part of the output and input counts when the provider reports them that way; they are shown separately for information. Costs are estimates from the run's price table, not invoices. No key or credential is stored in this file.
