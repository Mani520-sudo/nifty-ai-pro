# NIFTY AI PRO — combined independent review inbox

## HOLD — RESEARCH-021–023 revision 3, local verification pending

Revision 2 independently rejected despite 156/156 tests: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-021-023-r2.md (blob d06ecc679f0769c3e8bba87d725b24f7ea935d66).
Revision 3 candidate: https://github.com/Mani520-sudo/nifty-ai-pro/tree/99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1
Approved ancestor remains `b94f2b5d62c25739dde1917613d0fb9a05c5c7ec`. Do not execute premium review until owner reports local tests and releases HOLD.

Revision 3 retains verified training-window counts when later preprocessing fails, records zero for supplied zero-decision windows, preserves validated completed outcome window tables and hashes on later failure, records explicit per-window statuses and completeness, and compares actual dtype and exact fixed-offset metadata for reused empty witnesses. No whole-trial scores for partial outcomes. Completeness means all supplied windows processed, not full coverage. Private progress sinks are outputs only. Public prepare_fold API and model algorithms unchanged.

Expected local allowlisted suite: 159 methods (139 approved + 20 candidate). Exact candidate execution not yet verified. Runner unchanged. Future targeted review: reproduce both r2 blocking findings at both cadences, including earlier/later failing training windows, zero eligible/zero decisions, verified counts after fit or eval failure, first/later failing scoring window, completed empty windows, partial table keys and digest, complete outcome preservation on scoring error, absent versus unprocessed versus failed status, fixed-offset empty dtype controls incl nanosecond offsets, prior three fixes. Confirm no partial scoring or label feedback; reuse unchanged numerical/model evidence. Verify exact commit and all changed blobs and compile/run one final exact suite. Report independent findings without modifying candidate. Final review report: reviews/RESEARCH-021-023-r3.md on review/cts-results.

Public code and synthetic fixtures only. No actual historical admission, acquisition, training on real data, broker calls, secrets, employer data, holdout, spending or merges. Original artifact authentication, historical release/rights/custody, calibration, statistical validation and executable option economics remain blocked. Conserve premium credits until release.
