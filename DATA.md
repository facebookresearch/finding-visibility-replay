# Finding visibility: recorded scope control

`observations.json` holds two `focal_reported` booleans per case, in narrower,
then broader view order. `reference.json` holds the pre-existing independent
`reference_focal_present` verdict for each case. The four positional keys are
local to this reader. No case or program identity, finding location, source
text, report text, tool configuration, or instructions are included.

This is the complete four-case scope-control slice, not a sample selected for
matching outcomes. Two of the four cases have the condition according to the
reference; two do not. Each view is evaluated over the same four cases. The
narrower view reports the condition in one of two reference-positive cases and
neither reference-negative case. The broader view reports it in both positive
cases and neither negative case. Overall agreement is 3/4 and 4/4, respectively.
The reader computes the four confusion counts and agreement; it does not treat
a missing report as an independent reference verdict.

This is an analysis of frozen scope-control outcomes. It does not replay the
control, verify any historical repair, or reproduce the whole study.
