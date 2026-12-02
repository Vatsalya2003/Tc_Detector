### haiku

First paid run: `../prompts-v1-vs-v2/cost_log-v2.jsonl` (same prompt and candidates; Experiment 1 was served from the cache).

|                           | observability-negatives | spring-petclinic-microservices |
|---------------------------|------------------------:|-------------------------------:|
| Claude calls              |                       6 |                              8 |
| API calls                 |                       6 |                              8 |
| Cache hits                |                       0 |                              0 |
| Failed calls              |                       0 |                              0 |
| Input tokens              |                   1,157 |                          1,167 |
| Output tokens             |                   1,214 |                          2,098 |
| Cache read tokens         |                  11,862 |                         13,839 |
| Cache write tokens        |                       0 |                          1,977 |
| Spent (USD)               |               $0.000841 |                      $0.001551 |
| Saved by cache (USD)      |               $0.000000 |                      $0.000000 |
| Candidates sent to Claude |                       6 |                              8 |
| Cost per candidate (USD)  |               $0.000140 |                      $0.000194 |
| Confirmed by Claude       |                       0 |                              8 |
| Cost per confirmed (USD)  |                     n/a |                      $0.000194 |
| Precision                 |                     n/a |                     1.00 (8/8) |
| Recall                    |                     n/a |                    0.24 (8/33) |

### sonnet

|                           | observability-negatives | spring-petclinic-microservices |
|---------------------------|------------------------:|-------------------------------:|
| Claude calls              |                       6 |                              8 |
| API calls                 |                       6 |                              8 |
| Cache hits                |                       0 |                              0 |
| Failed calls              |                       0 |                              0 |
| Input tokens              |                   1,157 |                          1,167 |
| Output tokens             |                   1,269 |                          1,906 |
| Cache read tokens         |                  11,862 |                         13,839 |
| Cache write tokens        |                       0 |                          1,977 |
| Spent (USD)               |               $0.016192 |                      $0.027723 |
| Saved by cache (USD)      |               $0.000000 |                      $0.000000 |
| Candidates sent to Claude |                       6 |                              8 |
| Cost per candidate (USD)  |               $0.002699 |                      $0.003465 |
| Confirmed by Claude       |                       0 |                              8 |
| Cost per confirmed (USD)  |                     n/a |                      $0.003465 |
| Precision                 |                     n/a |                     1.00 (8/8) |
| Recall                    |                     n/a |                    0.24 (8/33) |
